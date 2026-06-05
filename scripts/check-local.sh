#!/usr/bin/env bash
set -euo pipefail

URL="${AIHH_URL:-http://127.0.0.1:8787}"

echo "Проверяю $URL/api/health"
curl -s "$URL/api/health"
echo
echo

echo "Проверяю snapshot"
curl -s "$URL/api/snapshot" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
safe = {
    "documents_count": payload.get("documents_count"),
    "observations_count": payload.get("observations_count"),
    "attention_count": payload.get("attention_count"),
    "needs_review_count": payload.get("needs_review_count"),
    "status_counts": payload.get("status_counts"),
    "folder_counts": payload.get("folder_counts"),
}
print(json.dumps(safe, ensure_ascii=False, indent=2))
'
echo
