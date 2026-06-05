from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from .parser import parse_document
from .storage import DocumentStore


class BackgroundWorker:
    def __init__(self, store: DocumentStore, interval_seconds: float = 0.5):
        self.store = store
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, name="aihh-background-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def run_once(self) -> bool:
        job = self.store.claim_next_job()
        if not job:
            return False
        try:
            self._handle_job(job)
        except Exception as exc:  # pragma: no cover - defensive worker boundary
            self.store.fail_job(job["id"], str(exc))
            return True
        self.store.complete_job(job["id"])
        return True

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            did_work = self.run_once()
            if not did_work:
                time.sleep(self.interval_seconds)

    def _handle_job(self, job: dict[str, Any]) -> None:
        if job["job_type"] != "parse_document":
            raise ValueError(f"Unsupported job type: {job['job_type']}")

        document = self.store.get_document(job["document_id"])
        if not document:
            raise ValueError(f"Document not found: {job['document_id']}")

        analysis = parse_document(
            Path(document["stored_path"]),
            document["original_filename"],
            document.get("content_type"),
        )
        self.store.complete_document_analysis(document["id"], analysis)
