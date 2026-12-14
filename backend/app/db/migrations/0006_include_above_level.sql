-- The student's "show roles above my level" choice (POST /api/profile). preferred_role_types (0001)
-- holds their role-type choices: keys of career_taxonomy.ROLE_TYPE_CHOICES.

ALTER TABLE career_preferences ADD COLUMN include_above_level BOOLEAN NOT NULL DEFAULT FALSE;
