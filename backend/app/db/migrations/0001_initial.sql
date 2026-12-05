-- Initial Echelon schema. Mirrors the Databricks tables it replaces, using native Postgres types.
-- Applied once by postgres_service.run_migrations(); never edit after it has run anywhere. Add a new file instead.

CREATE TABLE student_profiles (
    firebase_uid TEXT PRIMARY KEY,
    major        TEXT,
    class_year   TEXT,
    bio          TEXT,
    skills       TEXT[] NOT NULL DEFAULT '{}',
    interests    TEXT[] NOT NULL DEFAULT '{}',
    coursework   TEXT[] NOT NULL DEFAULT '{}',
    experience   TEXT[] NOT NULL DEFAULT '{}',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE career_preferences (
    firebase_uid             TEXT PRIMARY KEY,
    career_tracks            JSONB NOT NULL DEFAULT '[]',
    preferred_role_types     TEXT[] NOT NULL DEFAULT '{}',
    preferred_locations      TEXT[] NOT NULL DEFAULT '{}',
    remote_preference        TEXT,
    industries_of_interest   TEXT[] NOT NULL DEFAULT '{}',
    technologies_to_use      TEXT[] NOT NULL DEFAULT '{}',
    technologies_to_learn    TEXT[] NOT NULL DEFAULT '{}',
    research_vs_industry     TEXT,
    startup_vs_large_company TEXT,
    career_goals             TEXT,
    other_preferences        TEXT,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE opportunities (
    id                              TEXT PRIMARY KEY,
    title                           TEXT NOT NULL,
    organization                    TEXT NOT NULL,
    opportunity_type                TEXT NOT NULL,
    description                     TEXT NOT NULL,
    source_url                      TEXT NOT NULL,
    source_name                     TEXT NOT NULL DEFAULT 'Unknown',
    source_age                      TEXT,
    active                          BOOLEAN NOT NULL DEFAULT true,
    first_seen_at                   TIMESTAMPTZ,
    last_seen_at                    TIMESTAMPTZ,
    skills                          TEXT[] NOT NULL DEFAULT '{}',
    interests                       TEXT[] NOT NULL DEFAULT '{}',
    eligibility                     TEXT[] NOT NULL DEFAULT '{}',
    majors                          TEXT[] NOT NULL DEFAULT '{}',
    class_years                     TEXT[] NOT NULL DEFAULT '{}',
    school_restrictions             TEXT[] NOT NULL DEFAULT '{}',
    eligibility_notes               TEXT[] NOT NULL DEFAULT '{}',
    degree_levels                   TEXT[] NOT NULL DEFAULT '{}',
    work_authorization_requirements TEXT[] NOT NULL DEFAULT '{}',
    career_tracks                   JSONB NOT NULL DEFAULT '[]',
    location                        TEXT,
    remote_status                   TEXT,
    time_commitment                 TEXT,
    compensation                    TEXT,
    deadline                        TEXT,
    apply_url                       TEXT,
    contact_name                    TEXT,
    contact_email                   TEXT,
    created_at                      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX opportunities_active_idx ON opportunities (active) WHERE active;

-- One row per (student, opportunity); a re-swipe overwrites the direction.
CREATE TABLE swipes (
    student_id     TEXT NOT NULL,
    opportunity_id TEXT NOT NULL REFERENCES opportunities (id) ON DELETE CASCADE,
    direction      TEXT NOT NULL CHECK (direction IN ('left', 'right')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id, opportunity_id)
);

CREATE TABLE saved_opportunities (
    student_id     TEXT NOT NULL,
    opportunity_id TEXT NOT NULL REFERENCES opportunities (id) ON DELETE CASCADE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id, opportunity_id)
);
