from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.health_helper.parser import parse_document
from backend.health_helper.storage import DocumentStore, safe_filename, sha256_file


IMPORTABLE_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".txt",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".heic",
    ".zip",
}

SKIPPED_EXTENSIONS = {".exe", ".inf"}
SKIPPED_NAMES = {"readme", "dicomdir"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Import a private medical ZIP archive into AI Health Helper.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--report", type=Path, default=Path("/private/tmp/ai-health-helper-import-report.json"))
    parser.add_argument(
        "--organized-dir",
        type=Path,
        default=Path("/private/tmp/ai-health-helper-dev/organized-medical-archive"),
    )
    args = parser.parse_args()

    store = DocumentStore()
    existing_hashes = {document["sha256"] for document in store.list_documents()}
    report = import_archive(args.archive, store, existing_hashes, args.organized_dir)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(compact_report(report, args.report, args.organized_dir), ensure_ascii=False, indent=2))


def import_archive(
    archive_path: Path,
    store: DocumentStore,
    existing_hashes: set[str],
    organized_dir: Path,
) -> dict[str, Any]:
    if not archive_path.exists():
        raise FileNotFoundError(archive_path)

    imported: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    duplicate_count = 0
    folder_counts: Counter[str] = Counter()
    date_counts: Counter[str] = Counter()

    organized_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            decoded_name = decode_zip_name(info.filename)
            if should_skip_entry(decoded_name, info):
                skipped.append({"path": decoded_name, "reason": "system_or_directory"})
                continue

            extension = Path(decoded_name).suffix.lower()
            if should_skip_dicom_part(decoded_name, extension):
                skipped.append({"path": decoded_name, "reason": "raw_dicom_part"})
                continue
            if extension in SKIPPED_EXTENSIONS:
                skipped.append({"path": decoded_name, "reason": "executable_or_autorun"})
                continue
            if extension not in IMPORTABLE_EXTENSIONS:
                skipped.append({"path": decoded_name, "reason": f"unsupported_extension:{extension or 'none'}"})
                continue

            with tempfile.NamedTemporaryFile(suffix=extension) as tmp:
                with archive.open(info) as source:
                    shutil.copyfileobj(source, tmp)
                tmp.flush()
                file_hash = sha256_file(Path(tmp.name))
                if file_hash in existing_hashes:
                    duplicate_count += 1
                    skipped.append({"path": decoded_name, "reason": "duplicate_sha256"})
                    continue

                original_name = Path(decoded_name).name
                content_type = guess_content_type(original_name)
                metadata = store.save_document_file(original_name, Path(tmp.name), content_type)
                analysis = parse_document(Path(metadata["stored_path"]), decoded_name, content_type)
                if not analysis.get("document_date"):
                    analysis["warnings"].append(
                        "Дата документа не определена автоматически. Для фото/сканов нужна OCR-проверка."
                    )
                record = {
                    **metadata,
                    "analysis": analysis,
                    "safety_note": "Decision-support only. Не является диагнозом и не заменяет консультацию врача.",
                }
                saved = store.add_record(record)
                existing_hashes.add(file_hash)
                folder = saved["analysis"].get("folder_label") or "Другое"
                date_bucket = make_date_bucket(saved["analysis"])
                folder_counts[folder] += 1
                date_counts[date_bucket] += 1
                organized_path = link_organized_file(organized_dir, folder, date_bucket, saved)
                imported.append(
                    {
                        "id": saved["id"],
                        "source_path": decoded_name,
                        "original_filename": saved["original_filename"],
                        "folder": folder,
                        "document_type": saved["analysis"].get("document_type_label"),
                        "document_date": saved["analysis"].get("document_date"),
                        "document_date_precision": saved["analysis"].get("document_date_precision"),
                        "status": saved["status"],
                        "organized_path": str(organized_path),
                    }
                )

    return {
        "archive": str(archive_path),
        "imported_count": len(imported),
        "duplicate_count": duplicate_count,
        "skipped_count": len(skipped),
        "folder_counts": dict(folder_counts),
        "date_counts": dict(sorted(date_counts.items(), reverse=True)),
        "imported": imported,
        "skipped": skipped,
    }


def decode_zip_name(name: str) -> str:
    try:
        return name.encode("cp437").decode("utf-8")
    except UnicodeError:
        return name


def should_skip_entry(name: str, info: zipfile.ZipInfo) -> bool:
    parts = [part for part in name.split("/") if part]
    if info.is_dir() or not parts:
        return True
    if parts[0] == "__MACOSX":
        return True
    basename = parts[-1]
    return basename == ".DS_Store" or basename.startswith("._")


def should_skip_dicom_part(name: str, extension: str) -> bool:
    normalized = name.lower().replace("\\", "/")
    basename = Path(normalized).name
    if basename in SKIPPED_NAMES:
        return True
    if "vidar dicom viewer" in normalized or "dicom viewer" in normalized:
        return True
    return "/dicom/" in normalized and not extension


def guess_content_type(filename: str) -> str | None:
    extension = Path(filename).suffix.lower()
    if extension == ".heic":
        return "image/heic"
    if extension == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if extension == ".doc":
        return "application/msword"
    return mimetypes.guess_type(filename)[0]


def make_date_bucket(analysis: dict[str, Any]) -> str:
    document_date = analysis.get("document_date")
    precision = analysis.get("document_date_precision")
    if not document_date:
        return "date_unknown"
    if precision == "year":
        return document_date[:4]
    if precision == "month":
        return document_date[:7]
    return document_date


def link_organized_file(
    organized_dir: Path,
    folder_label: str,
    date_bucket: str,
    document: dict[str, Any],
) -> Path:
    target_dir = organized_dir / safe_filename(folder_label) / date_bucket
    target_dir.mkdir(parents=True, exist_ok=True)
    link_name = f"{document['id']}-{safe_filename(document['original_filename'])}"
    link_path = target_dir / link_name
    if link_path.exists():
        return link_path
    try:
        os.symlink(document["stored_path"], link_path)
    except OSError:
        shutil.copyfile(document["stored_path"], link_path)
    return link_path


def compact_report(report: dict[str, Any], report_path: Path, organized_dir: Path) -> dict[str, Any]:
    skipped_reasons = Counter(item["reason"] for item in report["skipped"])
    return {
        "imported_count": report["imported_count"],
        "duplicate_count": report["duplicate_count"],
        "skipped_count": report["skipped_count"],
        "folder_counts": report["folder_counts"],
        "date_counts": report["date_counts"],
        "skipped_reasons": dict(skipped_reasons),
        "report_path": str(report_path),
        "organized_dir": str(organized_dir),
    }


if __name__ == "__main__":
    main()
