CREATE TABLE IF NOT EXISTS assistant_reports (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  mode TEXT NOT NULL,
  question TEXT,
  report_json JSONB NOT NULL,
  safety_boundaries_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_reports_document_created
  ON assistant_reports(document_id, created_at DESC);
