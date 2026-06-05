CREATE TABLE IF NOT EXISTS treatment_items (
  id TEXT PRIMARY KEY,
  user_scope TEXT NOT NULL DEFAULT 'local',
  name TEXT NOT NULL,
  dose TEXT NOT NULL DEFAULT '',
  time_of_day TEXT NOT NULL,
  stock_count INTEGER,
  status TEXT NOT NULL DEFAULT 'planned',
  stock_decremented BOOLEAN NOT NULL DEFAULT false,
  reminder_enabled BOOLEAN NOT NULL DEFAULT false,
  reminder_lead_minutes INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS treatment_notes (
  user_scope TEXT PRIMARY KEY DEFAULT 'local',
  note TEXT NOT NULL DEFAULT '',
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_treatment_items_user_time
  ON treatment_items(user_scope, time_of_day);

CREATE INDEX IF NOT EXISTS idx_treatment_items_status
  ON treatment_items(user_scope, status);
