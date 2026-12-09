CREATE TABLE session_successors (
  session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
  successor_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  token_enc TEXT NOT NULL
);
CREATE INDEX session_successors_target ON session_successors(successor_id);
