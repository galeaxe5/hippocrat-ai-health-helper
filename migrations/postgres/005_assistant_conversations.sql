CREATE TABLE IF NOT EXISTS assistant_threads (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  observation_id TEXT,
  title TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS assistant_messages (
  id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL REFERENCES assistant_threads(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  report_id TEXT REFERENCES assistant_reports(id) ON DELETE SET NULL,
  metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_threads_document_updated
  ON assistant_threads(document_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_assistant_threads_observation
  ON assistant_threads(observation_id);

CREATE INDEX IF NOT EXISTS idx_assistant_messages_thread_created
  ON assistant_messages(thread_id, created_at);
