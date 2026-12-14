-- Opportunities a student has applied to (POST /api/opportunities/{id}/apply), one row per pair.
-- status starts at 'applied'; later stages are for the student to set by hand.

CREATE TABLE applications (
    student_id     TEXT NOT NULL,
    opportunity_id TEXT NOT NULL REFERENCES opportunities (id) ON DELETE CASCADE,
    status         TEXT NOT NULL DEFAULT 'applied'
                   CHECK (status IN ('applied', 'interviewing', 'offer', 'rejected')),
    applied_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id, opportunity_id)
);
