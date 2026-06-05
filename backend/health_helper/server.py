from __future__ import annotations

import json
import mimetypes
import tempfile
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from . import __version__, settings
from .assistant import (
    assistant_report_to_message,
    generate_document_assistant_report,
    generate_general_health_assistant_report,
    generate_global_assistant_report,
    generate_selected_documents_assistant_report,
)
from .background import BackgroundWorker
from .ocr import get_ocr_runtime_status
from .parser import parse_document
from .storage import DocumentStore


STORE = DocumentStore()
WORKER = BackgroundWorker(STORE)


def document_has_readable_text(document: dict[str, object]) -> bool:
    analysis = document.get("analysis") if isinstance(document.get("analysis"), dict) else {}
    return bool(str(analysis.get("raw_text") or analysis.get("text_preview") or "").strip())


def ensure_document_ready_for_assistant(document: dict[str, object]) -> dict[str, object]:
    if document_has_readable_text(document):
        return document
    stored_path = document.get("stored_path")
    if not stored_path:
        return document
    file_path = Path(str(stored_path))
    if not file_path.exists():
        return document
    try:
        analysis = parse_document(
            file_path,
            str(document.get("original_filename") or file_path.name),
            document.get("content_type") if isinstance(document.get("content_type"), str) else None,
        )
        updated = STORE.complete_document_analysis(str(document["id"]), analysis)
    except Exception:
        return document
    return updated or document


def ensure_documents_ready_for_assistant(documents: list[dict[str, object]]) -> list[dict[str, object]]:
    return [ensure_document_ready_for_assistant(document) for document in documents]


class HealthHelperHandler(BaseHTTPRequestHandler):
    server_version = f"AIHealthHelper/{__version__}"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            self.send_json({"status": "ok", "version": __version__, "storage": STORE.backend})
            return
        if path == "/api/ocr/status":
            self.send_json(get_ocr_runtime_status())
            return
        if path == "/api/snapshot":
            self.send_json(STORE.build_snapshot())
            return
        if path == "/api/documents":
            self.send_json({"documents": STORE.list_documents()})
            return
        if path == "/api/jobs":
            self.send_json({"jobs": STORE.list_jobs()})
            return
        if path == "/api/treatment/plan":
            self.send_json(STORE.get_treatment_plan())
            return
        if path.startswith("/api/documents/"):
            self.handle_document_get(path)
            return
        if path.startswith("/api/assistant/threads/"):
            self.handle_assistant_thread_get(path)
            return
        self.serve_static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/documents":
            self.handle_upload()
            return
        if path == "/api/assistant/global":
            self.handle_global_assistant_post()
            return
        if path == "/api/assistant/general":
            self.handle_general_assistant_post()
            return
        if path == "/api/assistant/selected":
            self.handle_selected_assistant_post()
            return
        if path == "/api/treatment/items":
            self.handle_treatment_item_post()
            return
        if path.startswith("/api/documents/"):
            self.handle_document_post(path)
            return
        if path.startswith("/api/assistant/threads/"):
            self.handle_assistant_thread_post(path)
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/treatment/note":
            self.handle_treatment_note_patch()
            return
        if path.startswith("/api/treatment/items/"):
            self.handle_treatment_item_patch(path)
            return
        if path.startswith("/api/documents/"):
            self.handle_document_patch(path)
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/treatment/items/"):
            self.handle_treatment_item_delete(path)
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def handle_document_get(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) not in {3, 4}:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Document endpoint not found")
            return
        document_id = unquote(parts[2])
        document = STORE.get_document(document_id)
        if not document:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
            return
        if len(parts) == 4 and parts[3] == "file":
            self.send_file(Path(document["stored_path"]), document.get("content_type"), document.get("original_filename"))
            return
        if len(parts) == 4 and parts[3] == "assistant":
            self.send_json({"reports": STORE.list_assistant_reports(document_id)})
            return
        if len(parts) == 4 and parts[3] == "threads":
            self.send_json({"threads": STORE.list_assistant_threads(document_id)})
            return
        if len(parts) == 4:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Document endpoint not found")
            return
        self.send_json(document)

    def handle_document_post(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) == 4 and parts[3] == "assistant":
            document_id = unquote(parts[2])
            document = STORE.get_document(document_id)
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            document = ensure_document_ready_for_assistant(document)
            payload = self.read_json_body()
            question = payload.get("question") if isinstance(payload.get("question"), str) else None
            report = generate_document_assistant_report(document, question)
            saved = STORE.save_assistant_report(document_id, report)
            if not saved:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            self.send_json(saved)
            return

        if len(parts) == 4 and parts[3] == "reprocess":
            document_id = unquote(parts[2])
            document = STORE.get_document(document_id)
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            file_path = Path(str(document["stored_path"]))
            if not file_path.exists():
                self.send_error_json(HTTPStatus.NOT_FOUND, "Stored file not found")
                return
            analysis = parse_document(file_path, str(document["original_filename"]), document.get("content_type"))
            updated = STORE.complete_document_analysis(document_id, analysis)
            if not updated:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            self.send_json(updated)
            return

        if len(parts) == 4 and parts[3] == "threads":
            document_id = unquote(parts[2])
            document = STORE.get_document(document_id)
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            document = ensure_document_ready_for_assistant(document)
            payload = self.read_json_body()
            question = payload.get("question") if isinstance(payload.get("question"), str) else None
            observation_id = payload.get("observation_id") if isinstance(payload.get("observation_id"), str) else None
            title = payload.get("title") if isinstance(payload.get("title"), str) else None
            thread = STORE.create_assistant_thread(document_id, observation_id, title)
            if not thread:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document or observation not found")
                return
            self.send_json(self.create_assistant_turn(thread["id"], document, question, observation_id))
            return

        self.send_error_json(HTTPStatus.NOT_FOUND, "Document endpoint not found")

    def handle_global_assistant_post(self) -> None:
        payload = self.read_json_body()
        question = payload.get("question") if isinstance(payload.get("question"), str) else None
        report = generate_global_assistant_report(ensure_documents_ready_for_assistant(STORE.list_documents()), question)
        self.send_json({"report": report, "assistant_message": {"created_at": now_response_time()}})

    def handle_general_assistant_post(self) -> None:
        payload = self.read_json_body()
        question = payload.get("question") if isinstance(payload.get("question"), str) else None
        include_documents = bool(payload.get("include_documents"))
        documents = ensure_documents_ready_for_assistant(STORE.list_documents()) if include_documents else []
        report = generate_general_health_assistant_report(question, documents, include_documents)
        self.send_json({"report": report, "assistant_message": {"created_at": now_response_time()}})

    def handle_selected_assistant_post(self) -> None:
        payload = self.read_json_body()
        question = payload.get("question") if isinstance(payload.get("question"), str) else None
        document_ids = payload.get("document_ids") if isinstance(payload.get("document_ids"), list) else []
        clean_ids = [item for item in document_ids if isinstance(item, str)]
        if not clean_ids:
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Select at least one document")
            return
        documents = []
        missing = []
        for document_id in clean_ids:
            document = STORE.get_document(document_id)
            if document:
                documents.append(ensure_document_ready_for_assistant(document))
            else:
                missing.append(document_id)
        if missing:
            self.send_error_json(HTTPStatus.NOT_FOUND, f"Documents not found: {', '.join(missing)}")
            return
        report = generate_selected_documents_assistant_report(documents, question)
        self.send_json({"report": report, "assistant_message": {"created_at": now_response_time()}})

    def handle_treatment_item_post(self) -> None:
        payload = self.read_json_body()
        try:
            item = STORE.add_treatment_item(payload)
        except ValueError as exc:
            self.send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
            return
        self.send_json(item, HTTPStatus.CREATED)

    def handle_treatment_item_patch(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) != 4:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Treatment item endpoint not found")
            return
        item_id = unquote(parts[3])
        payload = self.read_json_body()
        try:
            item = STORE.update_treatment_item(item_id, payload)
        except ValueError as exc:
            self.send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
            return
        if not item:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Treatment item not found")
            return
        self.send_json(item)

    def handle_treatment_item_delete(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) != 4:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Treatment item endpoint not found")
            return
        item_id = unquote(parts[3])
        if not STORE.delete_treatment_item(item_id):
            self.send_error_json(HTTPStatus.NOT_FOUND, "Treatment item not found")
            return
        self.send_json({"deleted": True})

    def handle_treatment_note_patch(self) -> None:
        payload = self.read_json_body()
        note = payload.get("note") if isinstance(payload.get("note"), str) else ""
        self.send_json(STORE.update_treatment_note(note))

    def handle_assistant_thread_get(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) == 4:
            thread_id = unquote(parts[3])
            thread = STORE.get_assistant_thread(thread_id)
            if not thread:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Assistant thread not found")
                return
            self.send_json(thread)
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Assistant thread endpoint not found")

    def handle_assistant_thread_post(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) == 5 and parts[4] == "messages":
            thread_id = unquote(parts[3])
            thread = STORE.get_assistant_thread(thread_id)
            if not thread:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Assistant thread not found")
                return
            document = STORE.get_document(thread["document_id"])
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            document = ensure_document_ready_for_assistant(document)
            payload = self.read_json_body()
            question = payload.get("question") if isinstance(payload.get("question"), str) else None
            if not question:
                self.send_error_json(HTTPStatus.BAD_REQUEST, "Question is required")
                return
            self.send_json(self.create_assistant_turn(thread_id, document, question, thread.get("observation_id")))
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Assistant thread endpoint not found")

    def create_assistant_turn(
        self,
        thread_id: str,
        document: dict[str, object],
        question: str | None,
        observation_id: str | None = None,
    ) -> dict[str, object]:
        if question:
            user_message = STORE.add_assistant_message(
                thread_id,
                "user",
                question,
                metadata={"document_id": document["id"], "observation_id": observation_id},
            )
            if not user_message:
                self.send_error_json(HTTPStatus.BAD_REQUEST, "Could not save user message")
                return {}
        report = generate_document_assistant_report(document, question)
        saved_report = STORE.save_assistant_report(str(document["id"]), report)
        if not saved_report:
            self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
            return {}
        assistant_message = STORE.add_assistant_message(
            thread_id,
            "assistant",
            assistant_report_to_message(report),
            report_id=saved_report["id"],
            metadata={
                "document_id": document["id"],
                "observation_id": observation_id,
                "mode": report.get("mode"),
                "report": report,
            },
        )
        if not assistant_message:
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Could not save assistant message")
            return {}
        return {"thread": STORE.get_assistant_thread(thread_id), "report": saved_report["report"], "assistant_message": assistant_message}

    def handle_document_patch(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) == 4 and parts[3] == "review":
            document_id = unquote(parts[2])
            document = STORE.mark_reviewed(document_id)
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            self.send_json(document)
            return

        if len(parts) == 4 and parts[3] == "date":
            document_id = unquote(parts[2])
            patch = self.read_json_body()
            try:
                document = STORE.update_document_date(
                    document_id,
                    patch.get("document_date") if patch.get("document_date") else None,
                    str(patch.get("document_date_precision") or "day"),
                )
            except ValueError as exc:
                self.send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
                return
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            self.send_json(document)
            return

        if len(parts) == 4 and parts[3] == "classification":
            document_id = unquote(parts[2])
            patch = self.read_json_body()
            try:
                document = STORE.update_document_classification(document_id, str(patch.get("document_type") or ""))
            except ValueError as exc:
                self.send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
                return
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Document not found")
                return
            self.send_json(document)
            return

        if len(parts) == 5 and parts[3] == "observations":
            document_id = unquote(parts[2])
            observation_id = unquote(parts[4])
            patch = self.read_json_body()
            document = STORE.update_observation(document_id, observation_id, patch)
            if not document:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Observation not found")
                return
            self.send_json(document)
            return

        self.send_error_json(HTTPStatus.NOT_FOUND, "Document endpoint not found")

    def handle_upload(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0:
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Empty upload")
            return
        if content_length > settings.MAX_UPLOAD_BYTES:
            self.send_error_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "File is too large")
            return

        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("multipart/form-data"):
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Expected multipart/form-data")
            return

        raw_body = self.rfile.read(content_length)
        message = BytesParser(policy=default).parsebytes(
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + raw_body
        )
        file_part = None
        for part in message.iter_parts():
            if part.get_param("name", header="content-disposition") == "file":
                file_part = part
                break

        if file_part is None or not file_part.get_filename():
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Missing file field")
            return

        original_filename = Path(file_part.get_filename() or "document").name
        suffix = Path(original_filename).suffix.lower()
        if suffix not in settings.ALLOWED_EXTENSIONS:
            self.send_error_json(HTTPStatus.BAD_REQUEST, f"Unsupported file extension: {suffix or 'none'}")
            return

        payload = file_part.get_payload(decode=True) or b""
        if not payload:
            self.send_error_json(HTTPStatus.BAD_REQUEST, "Uploaded file is empty")
            return

        with tempfile.NamedTemporaryFile(delete=True) as tmp:
            tmp.write(payload)
            tmp.flush()
            metadata = STORE.save_document_file(original_filename, Path(tmp.name), file_part.get_content_type())

        stored_record = STORE.add_uploaded_document(metadata)
        STORE.enqueue_job("parse_document", stored_record["id"])
        self.send_json(stored_record, HTTPStatus.ACCEPTED)

    def read_json_body(self) -> dict[str, object]:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0:
            return {}
        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def serve_static(self, path: str) -> None:
        if path in {"", "/"}:
            file_path = settings.FRONTEND_DIR / "index.html"
        else:
            candidate = (settings.FRONTEND_DIR / path.lstrip("/")).resolve()
            if not str(candidate).startswith(str(settings.FRONTEND_DIR.resolve())):
                self.send_error_json(HTTPStatus.FORBIDDEN, "Forbidden")
                return
            file_path = candidate

        if not file_path.exists() or not file_path.is_file():
            self.send_error_json(HTTPStatus.NOT_FOUND, "File not found")
            return

        self.send_file(file_path, mimetypes.guess_type(str(file_path))[0])

    def send_file(self, file_path: Path, content_type: str | None = None, download_name: str | None = None) -> None:
        if not file_path.exists():
            self.send_error_json(HTTPStatus.NOT_FOUND, "File not found")
            return
        guessed_type = mimetypes.guess_type(download_name or str(file_path))[0]
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or guessed_type or "application/octet-stream")
        self.send_header("Content-Length", str(file_path.stat().st_size))
        if download_name:
            self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{quote(download_name)}")
        self.end_headers()
        with file_path.open("rb") as file:
            while True:
                chunk = file.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def send_json(self, payload: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status: HTTPStatus, message: str) -> None:
        self.send_json({"error": message}, status)

    def log_message(self, format: str, *args: object) -> None:
        return


def run(host: str = settings.HOST, port: int = settings.PORT) -> None:
    settings.ensure_data_dirs()
    WORKER.start()
    httpd = ThreadingHTTPServer((host, port), HealthHelperHandler)
    print(f"AI Health Helper MVP running at http://{host}:{port}")
    httpd.serve_forever()


def now_response_time() -> str:
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    run()
