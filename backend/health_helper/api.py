from __future__ import annotations

import shutil
import tempfile
import mimetypes
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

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


app = FastAPI(title="AI Health Helper API", version=__version__)
store = DocumentStore()
worker = BackgroundWorker(store)


class AssistantRequest(BaseModel):
    question: str | None = None
    observation_id: str | None = None


class GeneralAssistantRequest(BaseModel):
    question: str | None = None
    include_documents: bool = False


class SelectedAssistantRequest(BaseModel):
    question: str | None = None
    document_ids: list[str] = []


class AssistantThreadRequest(BaseModel):
    question: str | None = None
    observation_id: str | None = None
    title: str | None = None


class AssistantMessageRequest(BaseModel):
    question: str


class TreatmentItemRequest(BaseModel):
    name: str
    dose: str | None = ""
    doctor_note: str | None = ""
    time: str
    stock: int | None = None
    reminder_enabled: bool = False
    reminder_lead_minutes: int = 0


class TreatmentItemPatch(BaseModel):
    name: str | None = None
    dose: str | None = None
    doctor_note: str | None = None
    time: str | None = None
    stock: int | None = None
    status: str | None = None
    reminder_enabled: bool | None = None
    reminder_lead_minutes: int | None = None


class TreatmentNoteRequest(BaseModel):
    note: str = ""


class DocumentClassificationPatch(BaseModel):
    document_type: str


@app.on_event("startup")
def start_worker() -> None:
    worker.start()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "backend": "fastapi", "storage": store.backend}


@app.get("/api/ocr/status")
def ocr_status() -> dict[str, object]:
    return get_ocr_runtime_status()


@app.get("/api/snapshot")
def snapshot() -> dict[str, object]:
    return store.build_snapshot()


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
        updated = store.complete_document_analysis(str(document["id"]), analysis)
    except Exception:
        return document
    return updated or document


def ensure_documents_ready_for_assistant(documents: list[dict[str, object]]) -> list[dict[str, object]]:
    return [ensure_document_ready_for_assistant(document) for document in documents]


@app.get("/api/documents")
def list_documents() -> dict[str, object]:
    return {"documents": store.list_documents()}


@app.get("/api/jobs")
def list_jobs() -> dict[str, object]:
    return {"jobs": store.list_jobs()}


@app.get("/api/treatment/plan")
def get_treatment_plan() -> dict[str, object]:
    return store.get_treatment_plan()


@app.post("/api/treatment/items", status_code=201)
def create_treatment_item(payload: TreatmentItemRequest) -> dict[str, object]:
    try:
        return store.add_treatment_item(payload.dict())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/treatment/items/{item_id}")
def update_treatment_item(item_id: str, payload: TreatmentItemPatch) -> dict[str, object]:
    patch = payload.dict(exclude_unset=True)
    try:
        item = store.update_treatment_item(item_id, patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not item:
        raise HTTPException(status_code=404, detail="Treatment item not found")
    return item


@app.delete("/api/treatment/items/{item_id}")
def delete_treatment_item(item_id: str) -> dict[str, object]:
    deleted = store.delete_treatment_item(item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Treatment item not found")
    return {"deleted": True}


@app.patch("/api/treatment/note")
def update_treatment_note(payload: TreatmentNoteRequest) -> dict[str, object]:
    return store.update_treatment_note(payload.note)


@app.post("/api/assistant/global")
def create_global_assistant_report(payload: AssistantRequest | None = None) -> dict[str, object]:
    report = generate_global_assistant_report(
        ensure_documents_ready_for_assistant(store.list_documents()),
        payload.question if payload else None,
    )
    return {"report": report}


@app.post("/api/assistant/general")
def create_general_health_assistant_report(payload: GeneralAssistantRequest | None = None) -> dict[str, object]:
    payload = payload or GeneralAssistantRequest()
    documents = ensure_documents_ready_for_assistant(store.list_documents()) if payload.include_documents else []
    report = generate_general_health_assistant_report(payload.question, documents, payload.include_documents)
    return {"report": report}


@app.post("/api/assistant/selected")
def create_selected_documents_assistant_report(payload: SelectedAssistantRequest) -> dict[str, object]:
    if not payload.document_ids:
        raise HTTPException(status_code=400, detail="Select at least one document")
    documents = []
    missing = []
    for document_id in payload.document_ids:
        document = store.get_document(document_id)
        if document:
            documents.append(ensure_document_ready_for_assistant(document))
        else:
            missing.append(document_id)
    if missing:
        raise HTTPException(status_code=404, detail=f"Documents not found: {', '.join(missing)}")
    report = generate_selected_documents_assistant_report(documents, payload.question)
    return {"report": report}


@app.get("/api/documents/{document_id}")
def get_document(document_id: str) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.post("/api/documents/{document_id}/assistant")
def create_document_assistant_report(document_id: str, payload: AssistantRequest | None = None) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    document = ensure_document_ready_for_assistant(document)
    report = generate_document_assistant_report(document, payload.question if payload else None)
    saved = store.save_assistant_report(document_id, report)
    if not saved:
        raise HTTPException(status_code=404, detail="Document not found")
    return saved


@app.post("/api/documents/{document_id}/reprocess")
def reprocess_document(document_id: str) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    file_path = Path(document["stored_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found")
    analysis = parse_document(file_path, document["original_filename"], document.get("content_type"))
    updated = store.complete_document_analysis(document_id, analysis)
    if not updated:
        raise HTTPException(status_code=404, detail="Document not found")
    return updated


@app.get("/api/documents/{document_id}/assistant")
def list_document_assistant_reports(document_id: str) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"reports": store.list_assistant_reports(document_id)}


@app.get("/api/documents/{document_id}/threads")
def list_document_assistant_threads(document_id: str) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"threads": store.list_assistant_threads(document_id)}


@app.post("/api/documents/{document_id}/threads")
def create_document_assistant_thread(document_id: str, payload: AssistantThreadRequest | None = None) -> dict[str, object]:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    document = ensure_document_ready_for_assistant(document)
    payload = payload or AssistantThreadRequest()
    thread = store.create_assistant_thread(document_id, payload.observation_id, payload.title)
    if not thread:
        raise HTTPException(status_code=404, detail="Document or observation not found")
    return create_assistant_turn(thread["id"], document, payload.question, payload.observation_id)


@app.get("/api/assistant/threads/{thread_id}")
def get_assistant_thread(thread_id: str) -> dict[str, object]:
    thread = store.get_assistant_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Assistant thread not found")
    return thread


@app.post("/api/assistant/threads/{thread_id}/messages")
def create_assistant_thread_message(thread_id: str, payload: AssistantMessageRequest) -> dict[str, object]:
    thread = store.get_assistant_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Assistant thread not found")
    document = store.get_document(thread["document_id"])
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    document = ensure_document_ready_for_assistant(document)
    return create_assistant_turn(thread_id, document, payload.question, thread.get("observation_id"))


def create_assistant_turn(
    thread_id: str,
    document: dict[str, object],
    question: str | None,
    observation_id: str | None = None,
) -> dict[str, object]:
    if question:
        user_message = store.add_assistant_message(
            thread_id,
            "user",
            question,
            metadata={"document_id": document["id"], "observation_id": observation_id},
        )
        if not user_message:
            raise HTTPException(status_code=400, detail="Could not save user message")
    report = generate_document_assistant_report(document, question)
    saved_report = store.save_assistant_report(str(document["id"]), report)
    if not saved_report:
        raise HTTPException(status_code=404, detail="Document not found")
    assistant_message = store.add_assistant_message(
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
        raise HTTPException(status_code=400, detail="Could not save assistant message")
    thread = store.get_assistant_thread(thread_id)
    return {"thread": thread, "report": saved_report["report"], "assistant_message": assistant_message}


@app.get("/api/documents/{document_id}/file")
def get_document_file(document_id: str) -> FileResponse:
    document = store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    file_path = Path(document["stored_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    filename = document.get("original_filename") or file_path.name
    media_type = document.get("content_type") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return FileResponse(file_path, media_type=media_type, filename=filename, content_disposition_type="inline")


@app.post("/api/documents", status_code=201)
async def upload_document(file: UploadFile = File(...)) -> dict[str, object]:
    original_filename = Path(file.filename or "document").name
    suffix = Path(original_filename).suffix.lower()
    if suffix not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file extension: {suffix or 'none'}")

    with tempfile.NamedTemporaryFile(delete=True) as tmp:
        with open(tmp.name, "wb") as handle:
            shutil.copyfileobj(file.file, handle)
        temp_path = Path(tmp.name)
        if temp_path.stat().st_size <= 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        if temp_path.stat().st_size > settings.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File is too large")
        metadata = store.save_document_file(original_filename, temp_path, file.content_type)

    document = store.add_uploaded_document(metadata)
    store.enqueue_job("parse_document", document["id"])
    return document


@app.patch("/api/documents/{document_id}/review")
def review_document(document_id: str) -> dict[str, object]:
    document = store.mark_reviewed(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.patch("/api/documents/{document_id}/date")
def update_document_date(document_id: str, patch: dict[str, object]) -> dict[str, object]:
    try:
        document = store.update_document_date(
            document_id,
            str(patch["document_date"]) if patch.get("document_date") else None,
            str(patch.get("document_date_precision") or "day"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.patch("/api/documents/{document_id}/classification")
def update_document_classification(document_id: str, patch: DocumentClassificationPatch) -> dict[str, object]:
    try:
        document = store.update_document_classification(document_id, patch.document_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.patch("/api/documents/{document_id}/observations/{observation_id}")
def update_observation(document_id: str, observation_id: str, patch: dict[str, object]) -> dict[str, object]:
    document = store.update_observation(document_id, observation_id, patch)
    if not document:
        raise HTTPException(status_code=404, detail="Observation not found")
    return document


app.mount("/", StaticFiles(directory=settings.FRONTEND_DIR, html=True), name="frontend")
