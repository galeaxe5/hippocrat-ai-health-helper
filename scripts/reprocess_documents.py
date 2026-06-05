from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.health_helper.parser import parse_document
from backend.health_helper.storage import DocumentStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-run OCR/parser for existing AI Health Helper documents.")
    parser.add_argument("--only-needs-review", action="store_true")
    parser.add_argument("--only-missing-text", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    store = DocumentStore()
    documents = store.list_documents()
    selected = select_documents(documents, args.only_needs_review, args.only_missing_text, args.limit)

    updated: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    for document in selected:
        file_path = Path(document["stored_path"])
        if not file_path.exists():
            failed.append({"id": document["id"], "filename": document["original_filename"], "error": "stored file missing"})
            continue
        try:
            analysis = parse_document(file_path, document["original_filename"], document.get("content_type"))
            saved = store.complete_document_analysis(document["id"], analysis)
        except Exception as exc:
            failed.append({"id": document["id"], "filename": document["original_filename"], "error": str(exc)})
            continue
        if saved:
            updated.append(
                {
                    "id": saved["id"],
                    "filename": saved["original_filename"],
                    "status": saved["status"],
                    "document_date": saved["analysis"].get("document_date"),
                    "extraction_method": saved["analysis"].get("extraction_method"),
                    "warnings": saved["analysis"].get("warnings", []),
                }
            )

    print(
        json.dumps(
            {
                "selected_count": len(selected),
                "updated_count": len(updated),
                "failed_count": len(failed),
                "updated": updated,
                "failed": failed,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def select_documents(
    documents: list[dict[str, Any]],
    only_needs_review: bool,
    only_missing_text: bool,
    limit: int,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for document in documents:
        analysis = document.get("analysis", {})
        if only_needs_review and not analysis.get("needs_user_review"):
            continue
        if only_missing_text and analysis.get("raw_text"):
            continue
        selected.append(document)
        if limit and len(selected) >= limit:
            break
    return selected


if __name__ == "__main__":
    main()
