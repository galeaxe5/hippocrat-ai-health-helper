from __future__ import annotations

import os
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = REPO_ROOT / "frontend"

DATA_DIR = Path(os.environ.get("AIHH_DATA_DIR", REPO_ROOT / ".local-data")).resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
DOCUMENTS_DB_PATH = DATA_DIR / "documents.json"
SQLITE_DB_PATH = Path(os.environ.get("AIHH_SQLITE_DB_PATH", DATA_DIR / "health_helper.sqlite3")).resolve()
DATABASE_URL = os.environ.get("AIHH_DATABASE_URL", "")
MIGRATIONS_DIR = REPO_ROOT / "migrations"

HOST = os.environ.get("AIHH_HOST", "127.0.0.1")
PORT = int(os.environ.get("AIHH_PORT", "8787"))

MAX_UPLOAD_BYTES = int(os.environ.get("AIHH_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg", ".docx", ".doc", ".heic", ".zip"}
OCR_LANGUAGES = os.environ.get("AIHH_OCR_LANGUAGES", "rus+eng")
OCR_TIMEOUT_SECONDS = int(os.environ.get("AIHH_OCR_TIMEOUT_SECONDS", "45"))
REMOTE_OCR_ENABLED = os.environ.get("AIHH_REMOTE_OCR_ENABLED", "").lower() in {"1", "true", "yes", "on"}
REMOTE_OCR_SSH_HOST = os.environ.get("AIHH_REMOTE_OCR_SSH_HOST", "")
REMOTE_OCR_SSH_CONFIG = os.environ.get("AIHH_REMOTE_OCR_SSH_CONFIG", "")
REMOTE_OCR_TMP_DIR = os.environ.get("AIHH_REMOTE_OCR_TMP_DIR", "/tmp")


def ensure_data_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
