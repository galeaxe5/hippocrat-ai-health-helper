CREATE TABLE IF NOT EXISTS assistant_reports (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  mode TEXT NOT NULL,
  question TEXT,
  report_json TEXT NOT NULL,
  safety_boundaries_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_reports_document_created
  ON assistant_reports(document_id, created_at DESC);
