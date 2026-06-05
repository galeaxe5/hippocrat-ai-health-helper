from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import settings
from .parser import DOCUMENT_TYPES, compute_flag, get_document_folder, parse_numeric


PROCESSING_STATUSES = {"uploaded", "text_extracted", "parsed", "needs_review", "reviewed"}
TREATMENT_STATUSES = {"planned", "taken", "skipped"}
DEFAULT_USER_SCOPE = "local"


class DocumentStore:
    def __init__(
        self,
        db_path: Path = settings.SQLITE_DB_PATH,
        uploads_dir: Path = settings.UPLOADS_DIR,
        database_url: str | None = None,
    ):
        self.db_path = db_path
        self.uploads_dir = uploads_dir
        self.database_url = database_url if database_url is not None else settings.DATABASE_URL
        self.backend = "postgres" if self.database_url.startswith(("postgres://", "postgresql://")) else "sqlite"
        settings.ensure_data_dirs()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._apply_migrations()
        self._migrate_legacy_json_if_needed()

    def save_document_file(self, original_filename: str, temp_path: Path, content_type: str | None) -> dict[str, Any]:
        document_id = make_document_id()
        safe_name = safe_filename(original_filename)
        stored_name = f"{document_id}-{safe_name}"
        stored_path = self.uploads_dir / stored_name
        shutil.copyfile(temp_path, stored_path)

        return {
            "id": document_id,
            "original_filename": original_filename,
            "stored_filename": stored_name,
            "stored_path": str(stored_path),
            "content_type": content_type,
            "size_bytes": stored_path.stat().st_size,
            "sha256": sha256_file(stored_path),
            "created_at": now_iso(),
        }

    def add_record(self, record: dict[str, Any]) -> dict[str, Any]:
        analysis = record.get("analysis", {})
        status = "needs_review" if analysis.get("needs_user_review") else "parsed"
        record = {**record, "status": status}

        with self._connect() as conn:
            self._insert_record(conn, record)
            self._add_audit(conn, "document_uploaded", "document", record["id"], {"filename": record["original_filename"]})
            self._add_audit(
                conn,
                "document_parsed",
                "document",
                record["id"],
                {"status": status, "document_type": analysis.get("document_type")},
            )
        return self.get_document(record["id"]) or record

    def add_uploaded_document(self, metadata: dict[str, Any]) -> dict[str, Any]:
        created_at = metadata.get("created_at") or now_iso()
        record = {
            **metadata,
            "status": "uploaded",
            "updated_at": created_at,
            "analysis": empty_analysis(),
            "safety_note": "Decision-support only. Не является диагнозом и не заменяет консультацию врача.",
        }
        with self._connect() as conn:
            self._insert_record(conn, record)
            self._add_audit(conn, "document_uploaded", "document", record["id"], {"filename": record["original_filename"]})
        return self.get_document(record["id"]) or record

    def complete_document_analysis(self, document_id: str, analysis: dict[str, Any]) -> dict[str, Any] | None:
        updated_at = now_iso()
        status = "needs_review" if analysis.get("needs_user_review") else "parsed"
        with self._connect() as conn:
            exists = conn.execute(self._q("SELECT id FROM documents WHERE id = ?"), (document_id,)).fetchone()
            if not exists:
                return None
            conn.execute(
                self._q("UPDATE documents SET status = ?, updated_at = ? WHERE id = ?"),
                (status, updated_at, document_id),
            )
            self._replace_analysis(conn, document_id, analysis, updated_at)
            self._add_audit(
                conn,
                "document_parsed",
                "document",
                document_id,
                {"status": status, "document_type": analysis.get("document_type")},
            )
        return self.get_document(document_id)

    def enqueue_job(self, job_type: str, document_id: str) -> dict[str, Any]:
        job_id = f"job_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}"
        created_at = now_iso()
        with self._connect() as conn:
            conn.execute(
                self._q(
                    """
                    INSERT INTO processing_jobs(id, job_type, document_id, status, attempts, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (job_id, job_type, document_id, "pending", 0, created_at, created_at),
            )
            self._add_audit(conn, "job_enqueued", "document", document_id, {"job_id": job_id, "job_type": job_type})
        return {
            "id": job_id,
            "job_type": job_type,
            "document_id": document_id,
            "status": "pending",
            "attempts": 0,
            "created_at": created_at,
            "updated_at": created_at,
        }

    def claim_next_job(self) -> dict[str, Any] | None:
        now = now_iso()
        with self._connect() as conn:
            row = conn.execute(
                self._q(
                    """
                    SELECT * FROM processing_jobs
                    WHERE status = ?
                    ORDER BY created_at
                    LIMIT 1
                    """
                ),
                ("pending",),
            ).fetchone()
            if not row:
                return None
            conn.execute(
                self._q(
                    """
                    UPDATE processing_jobs
                    SET status = ?, attempts = attempts + 1, updated_at = ?, locked_at = ?
                    WHERE id = ?
                    """
                ),
                ("running", now, now, row["id"]),
            )
        job = dict(row)
        job["status"] = "running"
        job["attempts"] = int(job.get("attempts") or 0) + 1
        return job

    def complete_job(self, job_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._q("UPDATE processing_jobs SET status = ?, updated_at = ? WHERE id = ?"),
                ("completed", now_iso(), job_id),
            )

    def fail_job(self, job_id: str, error_message: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._q("UPDATE processing_jobs SET status = ?, error_message = ?, updated_at = ? WHERE id = ?"),
                ("failed", error_message[:1000], now_iso(), job_id),
            )

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._q(
                    """
                    SELECT * FROM processing_jobs
                    ORDER BY created_at DESC
                    LIMIT ?
                    """
                ),
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def list_documents(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
            return [self._build_document(conn, row) for row in rows]

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._q("SELECT * FROM documents WHERE id = ?"), (document_id,)).fetchone()
            if not row:
                return None
            return self._build_document(conn, row)

    def save_assistant_report(self, document_id: str, report: dict[str, Any]) -> dict[str, Any] | None:
        document = self.get_document(document_id)
        if not document:
            return None
        report_id = f"asst_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}"
        created_at = now_iso()
        safety_boundaries = report.get("safety_boundaries") or {}
        with self._connect() as conn:
            conn.execute(
                self._q(
                    """
                    INSERT INTO assistant_reports(
                      id, document_id, mode, question, report_json, safety_boundaries_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    report_id,
                    document_id,
                    report.get("mode") or "document_decision_support",
                    report.get("question"),
                    json.dumps(report, ensure_ascii=False),
                    json.dumps(safety_boundaries, ensure_ascii=False),
                    created_at,
                ),
            )
            self._add_audit(
                conn,
                "assistant_report_created",
                "document",
                document_id,
                {"assistant_report_id": report_id, "mode": report.get("mode")},
            )
        saved = self.get_assistant_report(report_id)
        return saved or {"id": report_id, "document_id": document_id, "created_at": created_at, "report": report}

    def get_assistant_report(self, report_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._q("SELECT * FROM assistant_reports WHERE id = ?"), (report_id,)).fetchone()
            return self._assistant_report_to_dict(row) if row else None

    def list_assistant_reports(self, document_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._q(
                    """
                    SELECT * FROM assistant_reports
                    WHERE document_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """
                ),
                (document_id, limit),
            ).fetchall()
            return [self._assistant_report_to_dict(row) for row in rows]

    def create_assistant_thread(
        self,
        document_id: str,
        observation_id: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any] | None:
        document = self.get_document(document_id)
        if not document:
            return None
        if observation_id and not self._document_has_observation(document, observation_id):
            return None

        thread_id = f"thread_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}"
        now = now_iso()
        thread_title = title or make_thread_title(document, observation_id)
        with self._connect() as conn:
            conn.execute(
                self._q(
                    """
                    INSERT INTO assistant_threads(
                      id, document_id, observation_id, title, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (thread_id, document_id, observation_id, thread_title, "open", now, now),
            )
            self._add_audit(
                conn,
                "assistant_thread_created",
                "document",
                document_id,
                {"thread_id": thread_id, "observation_id": observation_id},
            )
        return self.get_assistant_thread(thread_id)

    def get_assistant_thread(self, thread_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._q("SELECT * FROM assistant_threads WHERE id = ?"), (thread_id,)).fetchone()
            return self._assistant_thread_to_dict(conn, row) if row else None

    def list_assistant_threads(self, document_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._q(
                    """
                    SELECT * FROM assistant_threads
                    WHERE document_id = ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """
                ),
                (document_id, limit),
            ).fetchall()
            return [self._assistant_thread_to_dict(conn, row) for row in rows]

    def add_assistant_message(
        self,
        thread_id: str,
        role: str,
        content: str,
        report_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        if role not in {"system", "user", "assistant"}:
            return None
        thread = self.get_assistant_thread(thread_id)
        if not thread:
            return None
        message_id = f"msg_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}"
        now = now_iso()
        clean_content = " ".join(str(content or "").split())[:6000]
        if not clean_content:
            return None
        with self._connect() as conn:
            conn.execute(
                self._q(
                    """
                    INSERT INTO assistant_messages(
                      id, thread_id, role, content, report_id, metadata_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    message_id,
                    thread_id,
                    role,
                    clean_content,
                    report_id,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    now,
                ),
            )
            conn.execute(
                self._q("UPDATE assistant_threads SET updated_at = ? WHERE id = ?"),
                (now, thread_id),
            )
            self._add_audit(
                conn,
                "assistant_message_created",
                "assistant_thread",
                thread_id,
                {"message_id": message_id, "role": role, "report_id": report_id},
            )
        return self.get_assistant_message(message_id)

    def get_assistant_message(self, message_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._q("SELECT * FROM assistant_messages WHERE id = ?"), (message_id,)).fetchone()
            return self._assistant_message_to_dict(row) if row else None

    def get_treatment_plan(self, user_scope: str = DEFAULT_USER_SCOPE) -> dict[str, Any]:
        with self._connect() as conn:
            item_rows = conn.execute(
                self._q(
                    """
                    SELECT * FROM treatment_items
                    WHERE user_scope = ?
                    ORDER BY time_of_day, created_at
                    """
                ),
                (user_scope,),
            ).fetchall()
            note_row = conn.execute(
                self._q("SELECT * FROM treatment_notes WHERE user_scope = ?"),
                (user_scope,),
            ).fetchone()
            return {
                "user_scope": user_scope,
                "medications": [self._treatment_item_to_dict(item) for item in item_rows],
                "note": note_row["note"] if note_row else "",
                "note_updated_at": note_row["updated_at"] if note_row else None,
            }

    def add_treatment_item(self, item: dict[str, Any], user_scope: str = DEFAULT_USER_SCOPE) -> dict[str, Any]:
        name = " ".join(str(item.get("name") or "").split())[:80]
        time_of_day = validate_time_of_day(str(item.get("time") or item.get("time_of_day") or ""))
        if not name:
            raise ValueError("Treatment item name is required")
        stock_count = normalize_stock_count(item.get("stock", item.get("stock_count")))
        item_id = f"treat_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}"
        now = now_iso()
        with self._connect() as conn:
            conn.execute(
                self._q(
                    """
                    INSERT INTO treatment_items(
                      id, user_scope, name, dose, doctor_note, time_of_day, stock_count, status,
                      stock_decremented, reminder_enabled, reminder_lead_minutes,
                      created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    item_id,
                    user_scope,
                    name,
                    " ".join(str(item.get("dose") or "").split())[:80],
                    normalize_multiline_text(item.get("doctor_note"), 500),
                    time_of_day,
                    stock_count,
                    "planned",
                    False if self.backend == "postgres" else 0,
                    bool(item.get("reminder_enabled")) if self.backend == "postgres" else 1 if item.get("reminder_enabled") else 0,
                    normalize_reminder_lead(item.get("reminder_lead_minutes")),
                    now,
                    now,
                ),
            )
            self._add_audit(
                conn,
                "treatment_item_created",
                "treatment_item",
                item_id,
                {"user_scope": user_scope, "name": name, "time": time_of_day},
            )
        return self.get_treatment_item(item_id, user_scope) or {
            "id": item_id,
            "name": name,
            "time": time_of_day,
            "created_at": now,
            "updated_at": now,
        }

    def get_treatment_item(self, item_id: str, user_scope: str = DEFAULT_USER_SCOPE) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                self._q("SELECT * FROM treatment_items WHERE id = ? AND user_scope = ?"),
                (item_id, user_scope),
            ).fetchone()
            return self._treatment_item_to_dict(row) if row else None

    def update_treatment_item(
        self,
        item_id: str,
        patch: dict[str, Any],
        user_scope: str = DEFAULT_USER_SCOPE,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            current = conn.execute(
                self._q("SELECT * FROM treatment_items WHERE id = ? AND user_scope = ?"),
                (item_id, user_scope),
            ).fetchone()
            if not current:
                return None

            name = " ".join(str(patch.get("name", current["name"]) or "").split())[:80]
            if not name:
                raise ValueError("Treatment item name is required")
            dose = " ".join(str(patch.get("dose", current["dose"]) or "").split())[:80]
            doctor_note = normalize_multiline_text(patch.get("doctor_note", current["doctor_note"]), 500)
            time_of_day = validate_time_of_day(str(patch.get("time", patch.get("time_of_day", current["time_of_day"]))))
            status = str(patch.get("status", current["status"]) or "planned")
            if status not in TREATMENT_STATUSES:
                raise ValueError("Unsupported treatment status")

            stock_count = normalize_stock_count(patch.get("stock", patch.get("stock_count", current["stock_count"])))
            stock_decremented = bool(current["stock_decremented"])
            if status == "taken" and not stock_decremented and isinstance(stock_count, int) and stock_count > 0:
                stock_count -= 1
                stock_decremented = True

            reminder_enabled = bool(patch.get("reminder_enabled", current["reminder_enabled"]))
            reminder_lead = normalize_reminder_lead(patch.get("reminder_lead_minutes", current["reminder_lead_minutes"]))
            updated_at = now_iso()
            conn.execute(
                self._q(
                    """
                    UPDATE treatment_items
                    SET name = ?, dose = ?, doctor_note = ?, time_of_day = ?, stock_count = ?, status = ?,
                        stock_decremented = ?, reminder_enabled = ?, reminder_lead_minutes = ?,
                        updated_at = ?
                    WHERE id = ? AND user_scope = ?
                    """
                ),
                (
                    name,
                    dose,
                    doctor_note,
                    time_of_day,
                    stock_count,
                    status,
                    stock_decremented if self.backend == "postgres" else 1 if stock_decremented else 0,
                    reminder_enabled if self.backend == "postgres" else 1 if reminder_enabled else 0,
                    reminder_lead,
                    updated_at,
                    item_id,
                    user_scope,
                ),
            )
            self._add_audit(
                conn,
                "treatment_item_updated",
                "treatment_item",
                item_id,
                {"user_scope": user_scope, "status": status, "fields": sorted(patch.keys())},
            )
        return self.get_treatment_item(item_id, user_scope)

    def delete_treatment_item(self, item_id: str, user_scope: str = DEFAULT_USER_SCOPE) -> bool:
        with self._connect() as conn:
            current = conn.execute(
                self._q("SELECT id, name FROM treatment_items WHERE id = ? AND user_scope = ?"),
                (item_id, user_scope),
            ).fetchone()
            if not current:
                return False
            conn.execute(
                self._q("DELETE FROM treatment_items WHERE id = ? AND user_scope = ?"),
                (item_id, user_scope),
            )
            self._add_audit(
                conn,
                "treatment_item_deleted",
                "treatment_item",
                item_id,
                {"user_scope": user_scope, "name": current["name"]},
            )
            return True

    def update_treatment_note(self, note: str, user_scope: str = DEFAULT_USER_SCOPE) -> dict[str, Any]:
        clean_note = str(note or "").strip()[:700]
        updated_at = now_iso()
        with self._connect() as conn:
            exists = conn.execute(
                self._q("SELECT user_scope FROM treatment_notes WHERE user_scope = ?"),
                (user_scope,),
            ).fetchone()
            if exists:
                conn.execute(
                    self._q("UPDATE treatment_notes SET note = ?, updated_at = ? WHERE user_scope = ?"),
                    (clean_note, updated_at, user_scope),
                )
            else:
                conn.execute(
                    self._q("INSERT INTO treatment_notes(user_scope, note, updated_at) VALUES (?, ?, ?)"),
                    (user_scope, clean_note, updated_at),
                )
            self._add_audit(
                conn,
                "treatment_note_updated",
                "treatment_note",
                user_scope,
                {"length": len(clean_note)},
            )
        return {"user_scope": user_scope, "note": clean_note, "updated_at": updated_at}

    def mark_reviewed(self, document_id: str) -> dict[str, Any] | None:
        updated_at = now_iso()
        with self._connect() as conn:
            exists = conn.execute(self._q("SELECT id FROM documents WHERE id = ?"), (document_id,)).fetchone()
            if not exists:
                return None
            conn.execute(
                self._q("UPDATE documents SET status = ?, updated_at = ? WHERE id = ?"),
                ("reviewed", updated_at, document_id),
            )
            conn.execute(
                self._q("UPDATE document_classifications SET needs_user_review = 0 WHERE document_id = ?"),
                (document_id,),
            )
            conn.execute(
                self._q("UPDATE observations SET reviewed_by_user = 1, updated_at = ? WHERE document_id = ?"),
                (updated_at, document_id),
            )
            self._add_audit(conn, "document_reviewed", "document", document_id, {})
        return self.get_document(document_id)

    def update_observation(self, document_id: str, observation_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"name", "value", "unit", "reference_range"}
        updates = {key: value for key, value in patch.items() if key in allowed}
        with self._connect() as conn:
            current = conn.execute(
                self._q("SELECT * FROM observations WHERE id = ? AND document_id = ?"),
                (observation_id, document_id),
            ).fetchone()
            if not current:
                return None

            next_value = str(updates.get("value", current["value"]))
            next_reference = updates.get("reference_range", current["reference_range"])
            numeric_value = parse_numeric(next_value)
            abnormal_flag = compute_flag(numeric_value, next_reference) if numeric_value is not None else "unknown"
            updated_at = now_iso()

            conn.execute(
                self._q("""
                UPDATE observations
                SET name = ?, value = ?, numeric_value = ?, unit = ?, reference_range = ?,
                    abnormal_flag = ?, reviewed_by_user = 1, updated_at = ?
                WHERE id = ? AND document_id = ?
                """),
                (
                    str(updates.get("name", current["name"])),
                    next_value,
                    numeric_value,
                    updates.get("unit", current["unit"]),
                    next_reference,
                    abnormal_flag,
                    updated_at,
                    observation_id,
                    document_id,
                ),
            )
            conn.execute(
                self._q("UPDATE documents SET status = ?, updated_at = ? WHERE id = ?"),
                ("needs_review", updated_at, document_id),
            )
            conn.execute(
                self._q("UPDATE document_classifications SET needs_user_review = 1 WHERE document_id = ?"),
                (document_id,),
            )
            self._add_audit(
                conn,
                "observation_updated",
                "observation",
                observation_id,
                {"document_id": document_id, "fields": sorted(updates.keys())},
            )
        return self.get_document(document_id)

    def update_document_date(self, document_id: str, document_date: str | None, precision: str = "day") -> dict[str, Any] | None:
        if precision not in {"day", "month", "year", "unknown"}:
            raise ValueError("Unsupported date precision")
        if document_date:
            try:
                date.fromisoformat(document_date)
            except ValueError as exc:
                raise ValueError("Document date must use YYYY-MM-DD format") from exc
            if precision == "unknown":
                precision = "day"
        else:
            document_date = None
            precision = "unknown"

        updated_at = now_iso()
        with self._connect() as conn:
            exists = conn.execute(self._q("SELECT id FROM documents WHERE id = ?"), (document_id,)).fetchone()
            if not exists:
                return None
            conn.execute(
                self._q("""
                UPDATE document_classifications
                SET document_date = ?, document_date_precision = ?
                WHERE document_id = ?
                """),
                (document_date, precision, document_id),
            )
            conn.execute(
                self._q("UPDATE documents SET updated_at = ? WHERE id = ?"),
                (updated_at, document_id),
            )
            if document_date:
                conn.execute(
                    self._q("DELETE FROM document_warnings WHERE document_id = ? AND message LIKE ?"),
                    (document_id, "%Дата документа не определена%"),
                )
            self._add_audit(
                conn,
                "document_date_updated",
                "document",
                document_id,
                {"document_date": document_date, "precision": precision},
            )
        return self.get_document(document_id)

    def update_document_classification(self, document_id: str, document_type: str) -> dict[str, Any] | None:
        if document_type not in DOCUMENT_TYPES:
            raise ValueError("Unsupported document type")

        folder = get_document_folder(document_type)
        updated_at = now_iso()
        with self._connect() as conn:
            exists = conn.execute(self._q("SELECT id FROM documents WHERE id = ?"), (document_id,)).fetchone()
            if not exists:
                return None
            classification_exists = conn.execute(
                self._q("SELECT document_id FROM document_classifications WHERE document_id = ?"),
                (document_id,),
            ).fetchone()
            if classification_exists:
                conn.execute(
                    self._q("""
                    UPDATE document_classifications
                    SET document_type = ?, document_type_label = ?, folder_key = ?, folder_label = ?,
                        classification_confidence = ?, classification_reasons_json = ?, needs_user_review = ?
                    WHERE document_id = ?
                    """),
                    (
                        document_type,
                        DOCUMENT_TYPES[document_type],
                        folder["key"],
                        folder["label"],
                        1.0,
                        json.dumps(["user_corrected_document_type"], ensure_ascii=False),
                        True if self.backend == "postgres" else 1,
                        document_id,
                    ),
                )
            else:
                conn.execute(
                    self._q("""
                    INSERT INTO document_classifications(
                      document_id, document_type, document_type_label, folder_key, folder_label,
                      document_date, document_date_precision,
                      classification_confidence, classification_reasons_json, needs_user_review
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """),
                    (
                        document_id,
                        document_type,
                        DOCUMENT_TYPES[document_type],
                        folder["key"],
                        folder["label"],
                        None,
                        "unknown",
                        1.0,
                        json.dumps(["user_corrected_document_type"], ensure_ascii=False),
                        True if self.backend == "postgres" else 1,
                    ),
                )
            conn.execute(
                self._q("UPDATE documents SET status = ?, updated_at = ? WHERE id = ?"),
                ("needs_review", updated_at, document_id),
            )
            self._add_audit(
                conn,
                "document_classification_updated",
                "document",
                document_id,
                {"document_type": document_type, "folder_key": folder["key"]},
            )
        return self.get_document(document_id)

    def build_snapshot(self) -> dict[str, Any]:
        documents = self.list_documents()
        observations = [
            observation
            for document in documents
            for observation in document.get("analysis", {}).get("observations", [])
        ]
        attention_items = [
            observation
            for observation in observations
            if observation.get("abnormal_flag") in {"high", "low"}
        ]
        review_count = sum(1 for document in documents if document.get("analysis", {}).get("needs_user_review"))
        folder_counts: dict[str, dict[str, Any]] = {}
        status_counts: dict[str, int] = {}
        for document in documents:
            status = document.get("status", "uploaded")
            status_counts[status] = status_counts.get(status, 0) + 1
            analysis = document.get("analysis", {})
            fallback_folder = get_document_folder(analysis.get("document_type", "unknown"))
            folder_key = analysis.get("folder_key") or fallback_folder["key"]
            folder_label = analysis.get("folder_label") or fallback_folder["label"]
            if folder_key not in folder_counts:
                folder_counts[folder_key] = {"key": folder_key, "label": folder_label, "count": 0}
            folder_counts[folder_key]["count"] += 1

        return {
            "documents_count": len(documents),
            "observations_count": len(observations),
            "attention_count": len(attention_items),
            "needs_review_count": review_count,
            "status_counts": status_counts,
            "folder_counts": list(folder_counts.values()),
            "latest_documents": documents[:5],
            "attention_items": attention_items[:8],
        }

    def _connect(self):
        if self.backend == "postgres":
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:  # pragma: no cover - optional production dependency
                raise RuntimeError("PostgreSQL runtime requires psycopg[binary].") from exc
            return psycopg.connect(self.database_url, row_factory=dict_row)
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _apply_migrations(self) -> None:
        migrations_dir = settings.MIGRATIONS_DIR / self.backend
        if self.backend == "postgres" and not self.database_url:
            return
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            for path in sorted(migrations_dir.glob("*.sql")):
                version = path.stem
                applied = conn.execute(
                    self._q("SELECT version FROM schema_migrations WHERE version = ?"),
                    (version,),
                ).fetchone() if self._table_exists(conn, "schema_migrations") else None
                if applied:
                    continue
                if self.backend == "postgres":
                    for statement in split_sql_script(path.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (version, now_iso()),
                    )
                else:
                    conn.executescript(path.read_text(encoding="utf-8"))
                    conn.execute(
                        "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, now_iso()),
                    )

    def _migrate_legacy_json_if_needed(self) -> None:
        if self.backend != "sqlite":
            return
        legacy_path = settings.DOCUMENTS_DB_PATH
        if not legacy_path.exists():
            return
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) AS count FROM documents").fetchone()["count"]
            if count:
                return
            try:
                payload = json.loads(legacy_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return
            for record in reversed(payload.get("documents", [])):
                self._insert_record(conn, self._normalize_legacy_record(record))
                self._add_audit(conn, "legacy_document_imported", "document", record["id"], {})

    def _insert_record(self, conn: sqlite3.Connection, record: dict[str, Any]) -> None:
        analysis = record.get("analysis", {})
        fallback_folder = get_document_folder(analysis.get("document_type", "unknown"))
        created_at = record.get("created_at") or now_iso()
        status = record.get("status") or ("needs_review" if analysis.get("needs_user_review") else "parsed")
        if status not in PROCESSING_STATUSES:
            status = "uploaded"

        conn.execute(
            self._q("""
            INSERT OR REPLACE INTO documents(
              id, original_filename, stored_filename, stored_path, content_type,
              size_bytes, sha256, status, safety_note, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """).replace("INSERT OR REPLACE", "INSERT" if self.backend == "postgres" else "INSERT OR REPLACE"),
            (
                record["id"],
                record["original_filename"],
                record["stored_filename"],
                record["stored_path"],
                record.get("content_type"),
                int(record.get("size_bytes") or 0),
                record.get("sha256") or "",
                status,
                record.get("safety_note") or "Decision-support only. Не является диагнозом и не заменяет консультацию врача.",
                created_at,
                record.get("updated_at") or created_at,
            ),
        )
        self._replace_analysis(conn, record["id"], analysis, record.get("updated_at") or created_at)

    def _replace_analysis(self, conn, document_id: str, analysis: dict[str, Any], updated_at: str) -> None:
        fallback_folder = get_document_folder(analysis.get("document_type", "unknown"))
        conn.execute(self._q("DELETE FROM document_texts WHERE document_id = ?"), (document_id,))
        conn.execute(self._q("DELETE FROM document_classifications WHERE document_id = ?"), (document_id,))
        conn.execute(self._q("DELETE FROM document_summaries WHERE document_id = ?"), (document_id,))
        conn.execute(self._q("DELETE FROM observations WHERE document_id = ?"), (document_id,))
        conn.execute(self._q("DELETE FROM document_warnings WHERE document_id = ?"), (document_id,))
        conn.execute(
            self._q(
                """
                INSERT INTO document_texts(document_id, extraction_method, text_preview, raw_text)
                VALUES (?, ?, ?, ?)
                """
            ),
            (
                document_id,
                analysis.get("extraction_method") or "unknown",
                analysis.get("text_preview") or "",
                analysis.get("raw_text") or "",
            ),
        )
        conn.execute(
            self._q(
                """
                INSERT INTO document_classifications(
                  document_id, document_type, document_type_label, folder_key, folder_label,
                  document_date, document_date_precision,
                  classification_confidence, classification_reasons_json, needs_user_review
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
            ),
            (
                document_id,
                analysis.get("document_type") or "unknown",
                analysis.get("document_type_label") or "Неизвестный документ",
                analysis.get("folder_key") or fallback_folder["key"],
                analysis.get("folder_label") or fallback_folder["label"],
                analysis.get("document_date"),
                analysis.get("document_date_precision") or "unknown",
                float(analysis.get("classification_confidence") or 0),
                json.dumps(analysis.get("classification_reasons") or [], ensure_ascii=False),
                bool(analysis.get("needs_user_review")) if self.backend == "postgres" else 1 if analysis.get("needs_user_review") else 0,
            ),
        )
        conn.execute(
            self._q("INSERT INTO document_summaries(document_id, summary) VALUES (?, ?)"),
            (document_id, analysis.get("summary") or ""),
        )
        for observation in analysis.get("observations") or []:
            conn.execute(
                self._q("""
                INSERT INTO observations(
                  id, document_id, name, value, numeric_value, unit, reference_range,
                  abnormal_flag, source_fragment, confidence, reviewed_by_user, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """),
                (
                    observation.get("id") or str(uuid.uuid4()),
                    document_id,
                    observation.get("name") or "",
                    observation.get("value") or "",
                    observation.get("numeric_value"),
                    observation.get("unit"),
                    observation.get("reference_range"),
                    observation.get("abnormal_flag") or "unknown",
                    observation.get("source_fragment") or "",
                    float(observation.get("confidence") or 0),
                    bool(observation.get("reviewed_by_user")) if self.backend == "postgres" else 1 if observation.get("reviewed_by_user") else 0,
                    updated_at,
                ),
            )
        for warning in analysis.get("warnings") or []:
            conn.execute(
                self._q("INSERT INTO document_warnings(document_id, message) VALUES (?, ?)"),
                (document_id, warning),
            )

    def _build_document(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        document_id = row["id"]
        text_row = conn.execute(self._q("SELECT * FROM document_texts WHERE document_id = ?"), (document_id,)).fetchone()
        classification = conn.execute(
            self._q("SELECT * FROM document_classifications WHERE document_id = ?"),
            (document_id,),
        ).fetchone()
        summary = conn.execute(
            self._q("SELECT summary FROM document_summaries WHERE document_id = ?"),
            (document_id,),
        ).fetchone()
        warning_rows = conn.execute(
            self._q("SELECT message FROM document_warnings WHERE document_id = ? ORDER BY id"),
            (document_id,),
        ).fetchall()
        observation_rows = conn.execute(
            self._q("SELECT * FROM observations WHERE document_id = ? ORDER BY updated_at, id"),
            (document_id,),
        ).fetchall()

        analysis = {
            "document_type": classification["document_type"] if classification else "unknown",
            "document_type_label": classification["document_type_label"] if classification else "Неизвестный документ",
            "folder_key": classification["folder_key"] if classification else "other",
            "folder_label": classification["folder_label"] if classification else "Другое",
            "document_date": classification["document_date"] if classification else None,
            "document_date_precision": classification["document_date_precision"] if classification else "unknown",
            "classification_confidence": classification["classification_confidence"] if classification else 0,
            "classification_reasons": parse_json_field(classification["classification_reasons_json"]) if classification else [],
            "extraction_method": text_row["extraction_method"] if text_row else "unknown",
            "text_preview": text_row["text_preview"] if text_row else "",
            "observations": [self._observation_to_dict(item) for item in observation_rows],
            "summary": summary["summary"] if summary else "",
            "warnings": [item["message"] for item in warning_rows],
            "needs_user_review": bool(classification["needs_user_review"]) if classification else True,
            "parser_version": "local-rule-parser-v0.2",
        }

        stored_path = self._resolve_stored_path(row["stored_path"], row["stored_filename"])

        return {
            "id": row["id"],
            "original_filename": row["original_filename"],
            "stored_filename": row["stored_filename"],
            "stored_path": str(stored_path),
            "content_type": row["content_type"],
            "size_bytes": row["size_bytes"],
            "sha256": row["sha256"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "analysis": analysis,
            "safety_note": row["safety_note"],
        }

    def _resolve_stored_path(self, stored_path: str, stored_filename: str) -> Path:
        path = Path(stored_path)
        fallback = self.uploads_dir / stored_filename
        if fallback.exists() and path != fallback:
            return fallback
        try:
            if path.exists():
                return path
        except OSError:
            pass
        if fallback.exists():
            return fallback
        return path

    def _normalize_legacy_record(self, record: dict[str, Any]) -> dict[str, Any]:
        analysis = record.get("analysis", {})
        fallback_folder = get_document_folder(analysis.get("document_type", "unknown"))
        analysis.setdefault("folder_key", fallback_folder["key"])
        analysis.setdefault("folder_label", fallback_folder["label"])
        analysis.setdefault("raw_text", "")
        record.setdefault("status", "needs_review" if analysis.get("needs_user_review") else "parsed")
        return record

    def _observation_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "value": row["value"],
            "numeric_value": row["numeric_value"],
            "unit": row["unit"],
            "reference_range": row["reference_range"],
            "abnormal_flag": row["abnormal_flag"],
            "source_fragment": row["source_fragment"],
            "confidence": row["confidence"],
            "reviewed_by_user": bool(row["reviewed_by_user"]),
        }

    def _assistant_report_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "document_id": row["document_id"],
            "mode": row["mode"],
            "question": row["question"],
            "created_at": row["created_at"],
            "report": parse_json_field(row["report_json"]) or {},
            "safety_boundaries": parse_json_field(row["safety_boundaries_json"]) or {},
        }

    def _assistant_thread_to_dict(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        messages = conn.execute(
            self._q("SELECT * FROM assistant_messages WHERE thread_id = ? ORDER BY created_at, id"),
            (row["id"],),
        ).fetchall()
        return {
            "id": row["id"],
            "document_id": row["document_id"],
            "observation_id": row["observation_id"],
            "title": row["title"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "messages": [self._assistant_message_to_dict(item) for item in messages],
        }

    def _assistant_message_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "thread_id": row["thread_id"],
            "role": row["role"],
            "content": row["content"],
            "report_id": row["report_id"],
            "metadata": parse_json_field(row["metadata_json"]) or {},
            "created_at": row["created_at"],
        }

    def _treatment_item_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_scope": row["user_scope"],
            "name": row["name"],
            "dose": row["dose"],
            "doctor_note": row["doctor_note"],
            "time": row["time_of_day"],
            "time_of_day": row["time_of_day"],
            "stock": row["stock_count"],
            "stock_count": row["stock_count"],
            "status": row["status"],
            "stock_decremented": bool(row["stock_decremented"]),
            "reminder_enabled": bool(row["reminder_enabled"]),
            "reminder_lead_minutes": int(row["reminder_lead_minutes"] or 0),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _document_has_observation(self, document: dict[str, Any], observation_id: str) -> bool:
        observations = document.get("analysis", {}).get("observations", [])
        return any(item.get("id") == observation_id for item in observations)

    def _add_audit(
        self,
        conn: sqlite3.Connection,
        event_type: str,
        entity_type: str,
        entity_id: str,
        payload: dict[str, Any],
    ) -> None:
        conn.execute(
            self._q("INSERT INTO audit_log(event_type, entity_type, entity_id, payload_json, created_at) VALUES (?, ?, ?, ?, ?)"),
            (event_type, entity_type, entity_id, json.dumps(payload, ensure_ascii=False), now_iso()),
        )

    def _table_exists(self, conn: sqlite3.Connection, table_name: str) -> bool:
        if self.backend == "postgres":
            row = conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_name = %s",
                (table_name,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table_name,),
            ).fetchone()
        return bool(row)

    def _q(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.backend == "postgres" else sql


def make_document_id() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"doc_{timestamp}_{uuid.uuid4().hex[:10]}"


def safe_filename(filename: str) -> str:
    name = Path(filename or "document").name
    name = re.sub(r"[^A-Za-zА-Яа-яЁё0-9._ -]+", "_", name).strip(" .")
    return name or "document"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_json_field(value: Any) -> Any:
    if value is None:
        return []
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return []


def split_sql_script(script: str) -> list[str]:
    return [statement.strip() for statement in script.split(";") if statement.strip()]


def validate_time_of_day(value: str) -> str:
    if not re.fullmatch(r"[0-2]\d:[0-5]\d", value or ""):
        raise ValueError("Treatment time must use HH:MM format")
    hour = int(value.split(":", 1)[0])
    if hour > 23:
        raise ValueError("Treatment time must use HH:MM format")
    return value


def normalize_stock_count(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError) as exc:
        raise ValueError("Stock count must be a non-negative integer") from exc


def normalize_reminder_lead(value: Any) -> int:
    if value is None or value == "":
        return 0
    try:
        return max(0, min(1440, int(value)))
    except (TypeError, ValueError) as exc:
        raise ValueError("Reminder lead must be a non-negative integer") from exc


def normalize_multiline_text(value: Any, limit: int) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return "\n".join(line for line in lines if line)[:limit]


def make_thread_title(document: dict[str, Any], observation_id: str | None = None) -> str:
    if observation_id:
        for observation in document.get("analysis", {}).get("observations", []):
            if observation.get("id") == observation_id:
                return f"Показатель: {observation.get('name') or 'без названия'}"
    filename = document.get("original_filename") or "документ"
    return f"Документ: {filename}"[:180]


def empty_analysis() -> dict[str, Any]:
    folder = get_document_folder("unknown")
    return {
        "document_type": "unknown",
        "document_type_label": "Неизвестный документ",
        "folder_key": folder["key"],
        "folder_label": folder["label"],
        "document_date": None,
        "document_date_precision": "unknown",
        "classification_confidence": 0.0,
        "classification_reasons": [],
        "extraction_method": "pending",
        "text_preview": "",
        "raw_text": "",
        "observations": [],
        "summary": "Документ загружен и ожидает обработки.",
        "warnings": [],
        "needs_user_review": True,
        "parser_version": "local-rule-parser-v0.2",
    }
