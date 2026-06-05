CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  original_filename TEXT NOT NULL,
  stored_filename TEXT NOT NULL,
  stored_path TEXT NOT NULL,
  content_type TEXT,
  size_bytes BIGINT NOT NULL,
  sha256 TEXT NOT NULL,
  status TEXT NOT NULL,
  safety_note TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS document_texts (
  document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  extraction_method TEXT NOT NULL,
  text_preview TEXT NOT NULL,
  raw_text TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS document_classifications (
  document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  document_type TEXT NOT NULL,
  document_type_label TEXT NOT NULL,
  folder_key TEXT NOT NULL,
  folder_label TEXT NOT NULL,
  classification_confidence DOUBLE PRECISION NOT NULL,
  classification_reasons_json JSONB NOT NULL,
  needs_user_review BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS document_summaries (
  document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  value TEXT NOT NULL,
  numeric_value DOUBLE PRECISION,
  unit TEXT,
  reference_range TEXT,
  abnormal_flag TEXT NOT NULL,
  source_fragment TEXT NOT NULL,
  confidence DOUBLE PRECISION NOT NULL,
  reviewed_by_user BOOLEAN NOT NULL DEFAULT false,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS document_warnings (
  id BIGSERIAL PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
  id BIGSERIAL PRIMARY KEY,
  event_type TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  payload_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_observations_document_id ON observations(document_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_entity ON audit_log(entity_type, entity_id);
