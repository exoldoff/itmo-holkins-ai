CREATE TABLE sessions (
  id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
  created_at REAL NOT NULL, active_at REAL NOT NULL,
  revision INTEGER NOT NULL DEFAULT 0,
  mode TEXT NOT NULL DEFAULT 'consult', clarifications INTEGER NOT NULL DEFAULT 0,
  draft_enc TEXT NOT NULL, manual_draft INTEGER NOT NULL DEFAULT 0, model_turns INTEGER NOT NULL DEFAULT 0,
  pending_request TEXT
);
CREATE TABLE messages (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  request_id TEXT NOT NULL, role TEXT NOT NULL, body_enc TEXT NOT NULL,
  created_at REAL NOT NULL, UNIQUE(session_id, request_id, role)
);
CREATE TABLE requests (
  session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  id TEXT NOT NULL, payload_hash TEXT NOT NULL, status TEXT NOT NULL,
  response_enc TEXT, created_at REAL NOT NULL,
  PRIMARY KEY(session_id, id)
);
CREATE TABLE previews (
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  revision INTEGER NOT NULL, payload_enc TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE leads (
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,
  request_id TEXT NOT NULL, preview_id TEXT NOT NULL, payload_enc TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE outbox (
  lead_id TEXT PRIMARY KEY REFERENCES leads(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
  next_at REAL NOT NULL, error_code TEXT, telegram_message_id INTEGER
);
CREATE TABLE llm_calls (
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, ip_hash TEXT NOT NULL,
  day TEXT NOT NULL, month TEXT NOT NULL, created_at REAL NOT NULL,
  reserved_micros INTEGER NOT NULL, billed_micros INTEGER,
  status TEXT NOT NULL DEFAULT 'reserved', prompt_tokens INTEGER, completion_tokens INTEGER,
  latency_ms INTEGER, error_code TEXT
);
CREATE TABLE rate_events (scope TEXT NOT NULL, identity TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX messages_session ON messages(session_id, id);
CREATE INDEX calls_period ON llm_calls(month, day);
CREATE INDEX calls_session ON llm_calls(session_id);
CREATE INDEX calls_ip_day ON llm_calls(ip_hash, day);
CREATE INDEX rate_lookup ON rate_events(scope, identity, created_at);
CREATE INDEX outbox_due ON outbox(status, next_at);
CREATE INDEX sessions_active ON sessions(active_at);
