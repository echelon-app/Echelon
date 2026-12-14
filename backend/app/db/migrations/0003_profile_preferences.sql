-- Education details and the student's own feed preferences, sent by the app on POST /api/profile.
-- school is Echelon's code for the student's school ('vt' for the beta), so more schools can be added
-- without another migration. work_modes holds the app's choices: 'In-Person', 'Hybrid', 'Remote'.

ALTER TABLE student_profiles
    ADD COLUMN university TEXT,
    ADD COLUMN minor      TEXT,
    ADD COLUMN school     TEXT NOT NULL DEFAULT 'vt';

ALTER TABLE career_preferences
    ADD COLUMN work_modes TEXT[] NOT NULL DEFAULT '{}';
