ALTER TABLE sessions ADD COLUMN offer_available INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sessions ADD COLUMN offer_cooldown INTEGER NOT NULL DEFAULT 0;
ALTER TABLE llm_calls ADD COLUMN prompt_version TEXT NOT NULL DEFAULT 'legacy';
ALTER TABLE llm_calls ADD COLUMN provider TEXT;
ALTER TABLE llm_calls ADD COLUMN provider_request_id TEXT;
ALTER TABLE llm_calls ADD COLUMN validation_error TEXT;
CREATE TABLE call_traces (
  call_id TEXT PRIMARY KEY REFERENCES llm_calls(id) ON DELETE CASCADE,
  session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  request_enc TEXT NOT NULL, response_enc TEXT
);
