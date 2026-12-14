-- Who a listing is for: 'student', 'entry_level' or 'experienced' (set by classification at ingestion).
-- NULL until a listing is classified; ingestion re-classifies listings without a level.

ALTER TABLE opportunities ADD COLUMN level TEXT
    CHECK (level IN ('student', 'entry_level', 'experienced'));
