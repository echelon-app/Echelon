-- Text embeddings for vector matching (gemini-embedding-001, 768 dims, unit-normalized).
-- embedding_hash fingerprints the text that was embedded, so a vector is redone only when
-- that text or the model changes.

ALTER TABLE opportunities
    ADD COLUMN embedding       REAL[],
    ADD COLUMN embedding_model TEXT,
    ADD COLUMN embedding_hash  TEXT,
    ADD COLUMN embedded_at     TIMESTAMPTZ;

ALTER TABLE student_profiles
    ADD COLUMN embedding       REAL[],
    ADD COLUMN embedding_model TEXT,
    ADD COLUMN embedding_hash  TEXT,
    ADD COLUMN embedded_at     TIMESTAMPTZ;
