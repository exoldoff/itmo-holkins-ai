CREATE TABLE privacy_consents (
  session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  version TEXT NOT NULL,
  method TEXT NOT NULL CHECK (method IN ('chat_send', 'form_checkbox')),
  receipt_enc TEXT NOT NULL,
  created_at REAL NOT NULL,
  PRIMARY KEY(session_id, version, method)
);
