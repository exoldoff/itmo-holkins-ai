ALTER TABLE llm_calls ADD COLUMN model TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE llm_calls ADD COLUMN knowledge_version TEXT NOT NULL DEFAULT 'unknown';
