# Backend API

Base URL:
`http://localhost:8000`

## GET /health

Response:

{
  "status": "ok"
}

## GET /api/auth/me

Requires: `Authorization: Bearer <Firebase ID Token>`

Response:
```json
{
  "status": "authenticated",
  "uid": "user123",
  "email": "user@example.com",
  "token_data": { ... }
}
```

## GET /api/profile/me

Requires: `Authorization: Bearer <Firebase ID Token>`

Response: the authenticated user's `ProfileResponse` (a `StudentProfile` plus the work modes and locations the
student set) if a profile exists. Returns `404 Not Found` otherwise.
```json
{
  "major": "Computer Science",
  "class_year": "2028",
  "bio": null,
  "skills": ["Python", "Java"],
  "interests": ["AI", "Cybersecurity"],
  "coursework": ["CS 3114"],
  "experience": [],
  "university": "Virginia Tech",
  "minor": "Mathematics",
  "school": "vt",
  "work_mode_preferences": ["Hybrid", "Remote"],
  "location_preferences": ["Arlington, VA", "Remote"],
  "role_type_preferences": ["internship", "research"],
  "include_above_level": false
}
```
`work_mode_preferences`, `location_preferences` and `role_type_preferences` are `[]` when the student hasn't
set any; `include_above_level` is `false` by default.

## POST /api/profile/parse

Requires: `Authorization: Bearer <Firebase ID Token>`

Accepts:
multipart/form-data

Fields:
- resume: PDF file (`.pdf`, any case; max 10 MB)
- bio: optional string
- interests: optional string

Parses the resume for the student to **review**. Nothing is saved: the app saves the reviewed
profile with `POST /api/profile`. Only items explicitly written on the resume are extracted, and
skills and course codes are standardized (e.g. "python3" → "Python", "cs3114" → "CS 3114").

Returns `ParsedResume` (the `StudentProfile` fields except `school`, plus `graduation_year`):

```json
{
  "major": "Computer Science",
  "class_year": "Sophomore",
  "bio": null,
  "skills": ["Python", "Java"],
  "interests": ["AI", "Cybersecurity"],
  "coursework": ["CS 3114 - Data Structures and Algorithms"],
  "experience": ["Software Engineering Intern @ Acme"],
  "university": "Virginia Tech",
  "minor": null,
  "graduation_year": 2028
}
```

Errors:
- `400` not a PDF · `413` larger than 10 MB
- `503` Gemini is busy or out of quota: `"Resume reading is temporarily unavailable. Please enter your details manually."` (show manual entry)
- `500` other parsing failures

## POST /api/profile

Requires: `Authorization: Bearer <Firebase ID Token>`

Creates or replaces the authenticated user's profile (after resume review or manual entry).
Skills and course codes are standardized before saving; the response is what was stored.

Accepts JSON (`ProfileCreateRequest`):
```json
{
  "major": "Computer Science",
  "graduation_year": 2028,
  "skills": ["Python"],
  "interests": ["AI"],
  "coursework": ["Data Structures"],
  "experience": [],
  "bio": "Optional free-text bio.",
  "university": "Virginia Tech",
  "minor": "Mathematics",
  "school": "vt",
  "work_mode_preferences": ["Hybrid", "Remote"],
  "location_preferences": ["Arlington, VA", "Remote"],
  "role_type_preferences": ["internship", "research"],
  "include_above_level": false
}
```
`major` and `graduation_year` are required; the rest are optional. `graduation_year` is stored as the
string `class_year` (e.g. `"2028"`). Empty `university`/`minor` strings are stored as `null`.
`school` may only be `"vt"` (the default). `work_mode_preferences` items must be `"In-Person"`, `"Hybrid"` or
`"Remote"` (otherwise `422`). Locations are trimmed and de-duplicated (any case), at most 20.
`role_type_preferences` items must be `"internship"` (internships and co-ops), `"job"`, `"research"`, `"funding"`
(scholarships, fellowships, grants) or `"program"` (otherwise `422`); `[]` means every type.
`include_above_level: true` also shows experienced roles, and entry-level ones before the student's final year
(by default those show once the graduation year is at most next year).
Leaving out any of the four preference fields keeps the stored value; a value, even `[]`, replaces it. Other fields the app sends (`name`, `degree`, `gpa`, `compensation_preference`) are ignored.

Response: the saved `ProfileResponse` (same shape as `GET /api/profile/me`).

## DELETE /api/profile

Requires: `Authorization: Bearer <Firebase ID Token>`

Deletes the authenticated student's account: profile, preferences, swipes, saved opportunities and applications, then the
Firebase Auth user (server-side, so no recent sign-in is needed). Data is deleted first, so a failure never leaves
data behind for a deleted sign-in. Safe to retry; deleting an account that is already gone succeeds.

Response: `204 No Content`. The app should then sign out locally and clear its stored data.

Errors:
- `500` `"Failed to delete account. Please try again."` (nothing is cleared locally; retry)

## GET /api/vocab/{kind}

Requires: `Authorization: Bearer <Firebase ID Token>`

Suggestions for onboarding fields. `kind` is `skills` (O*NET software names plus known spellings, ranked by
how many occupations use them), `majors` or `minors` (Virginia Tech's official program names).

Query parameters:
- `q` (required, 1-80 characters): what the student has typed.
- `limit` (optional integer, default `8`, min `1`, max `20`).

Response: `VocabResponse`
```json
{
  "kind": "skills",
  "query": "pyton",
  "exact": null,
  "suggestions": [{ "value": "Python", "match": "fuzzy" }]
}
```
`exact` is the standard name when `q` is itself a recognized entry (e.g. `"js"` → `"JavaScript"`). `match` is one of
`exact`, `prefix`, `variant`, `word`, `contains`, `fuzzy`; `fuzzy` means a likely typo ("Did you mean …?").
Unknown `kind` or an empty `q` returns `422`.

---

## GET /api/opportunities/recommendations

Requires: `Authorization: Bearer <Firebase ID Token>`

Query parameters:
- `limit` (optional integer, default: `10`, min: `1`, max: `50`): Maximum number of recommendations to return.

Listings the student has already swiped (left or right) are never returned, so repeated calls bring new
cards until none are left (then `opportunities` is empty).

The student's work modes and locations (saved with `POST /api/profile`) filter the feed. Locations match by US
state ("Arlington, VA" also shows Reston, VA), and listings in a city the student picked rank higher. Remote
listings show unless the work modes leave out "Remote" (a "Remote" location counts as wanting remote work). With
only "Remote" chosen, on-site-only listings are hidden. "Hybrid" counts as on-site, since listings rarely say
hybrid. Listings whose location is missing or unreadable are always shown.

Response: `RecommendationsResponse`
```json
{
  "student_id": "user123",
  "opportunities": [
    {
      "opportunity": {
        "id": "opp-001",
        "title": "Systems Software Intern",
        "organization": "Virginia Tech CS Department",
        "opportunity_type": "internship",
        "description": "Work on distributed systems and cloud infrastructure.",
        "source_url": "https://cs.vt.edu/opp/001",
        "source_name": "VT CS",
        "source_age": null,
        "active": true,
        "first_seen_at": "2026-09-20T00:00:00Z",
        "last_seen_at": "2026-09-20T00:00:00Z",
        "skills": ["Python", "Linux"],
        "interests": ["Software Systems"],
        "eligibility": ["Undergraduate"],
        "majors": ["Computer Science"],
        "class_years": ["Junior", "Senior"],
        "school_restrictions": [],
        "eligibility_notes": [],
        "degree_levels": ["BS"],
        "work_authorization_requirements": [],
        "career_tracks": [
          {"track": "software_engineering", "weight": 1.0}
        ],
        "level": "student",
        "location": "Blacksburg, VA",
        "remote_status": "in_person",
        "time_commitment": "10 hrs/week",
        "compensation": "Paid",
        "deadline": "2026-12-01",
        "apply_url": "https://cs.vt.edu/apply/001",
        "contact_name": null,
        "contact_email": null
      },
      "score": 95,
      "match_reason": "Direct match for your Computer Science major, Linux skills, and systems interest.",
      "matched_traits": ["skills", "career_tracks"],
      "gaps": [],
      "career_track_fit": ["software_engineering"],
      "eligibility_status": "ELIGIBLE",
      "eligibility_notes": []
    }
  ]
    }
  ]
}
```

---

## POST /api/swipes

Requires: `Authorization: Bearer <Firebase ID Token>`

Accepts JSON:
```json
{
  "opportunity_id": "opp-001",
  "direction": "right"
}
```
*Note: `direction` can be "left" or "right". Right swipe saves the opportunity, left unsaves it.*

Response: `SwipeResponse`
```json
{
  "id": "dummy",
  "student_id": "user123",
  "opportunity_id": "opp-001",
  "direction": "right",
  "created_at": "2026-09-20T00:00:00Z"
}
```
*Label: UNIT-TESTED*

---

## GET /api/saved

Requires: `Authorization: Bearer <Firebase ID Token>`

Response: `SavedOpportunitiesResponse` (the student's matches, most recently saved first, and which of them they
applied to; the rest are "Not applied")
```json
{
  "student_id": "user123",
  "opportunities": [
    {
      "id": "opp-001",
      "title": "Systems Software Intern",
      ...
    }
  ],
  "applications": [
    {"opportunity_id": "opp-001", "status": "applied", "applied_at": "2026-12-13T15:04:05.123456Z"}
  ]
}
```
*Label: UNIT-TESTED*

---

## POST /api/saved/{opportunity_id}

Requires: `Authorization: Bearer <Firebase ID Token>`

Response:
```json
{
  "student_id": "user123",
  "opportunity_id": "opp-001"
}
```
*Label: UNIT-TESTED*

---

## DELETE /api/saved/{opportunity_id}

Requires: `Authorization: Bearer <Firebase ID Token>`

Removes the match and any application to it. A left swipe does the same.

Response:
```json
{
  "status": "success"
}
```
*Label: UNIT-TESTED*

---

## POST /api/opportunities/{opportunity_id}/apply

Requires: `Authorization: Bearer <Firebase ID Token>`

Records that the student applied, which moves the match to *Applied*. It also saves the opportunity as a match if
it wasn't one. Any request body is ignored (the token identifies the student). Idempotent: applying again
returns the first `applied_at` and keeps the current status.

Response: `Application`
```json
{"opportunity_id": "opp-001", "status": "applied", "applied_at": "2026-12-13T15:04:05.123456Z"}
```
`status` is one of `applied`, `interviewing`, `offer`, `rejected` (only `applied` is set today).

Errors: `404` `"Opportunity not found."`

---

## POST /api/agent/chat

Requires: `Authorization: Bearer <Firebase ID Token>`

Career-only chat with the Echelon agent. Uses the student's profile and current career preferences, and saves
any new preferences it learns (these feed career-track weighting in recommendations).

Accepts JSON:
```json
{ "message": "I'm looking for a data science internship in New York." }
```

Response:
```json
{
  "reply": "I've updated your career preferences to focus on data science roles in New York.",
  "preferences_updated": true
}
```
Returns `400` if the student has no profile yet.
*Label: UNIT-TESTED*

---

## Domain Models

These models describe the canonical JSON structure used internally and
returned by API endpoints. They are defined in `backend/app/models/`.

### StudentProfile

`backend/app/models/student.py`

```json
{
  "major":      "Computer Science",
  "class_year": "Sophomore",
  "bio":        "Optional free-text bio.",
  "skills":     ["Python", "Java"],
  "interests":  ["AI", "Cybersecurity"],
  "coursework": ["Data Structures"],
  "experience": ["SWE Intern @ Acme"],
  "university": "Virginia Tech",
  "minor": null,
  "school": "vt"
}
```

| Field        | Type           | Required | Notes            |
|--------------|----------------|----------|------------------|
| `major`      | string or null | No       |                  |
| `class_year` | string or null | No       |                  |
| `bio`        | string or null | No       |                  |
| `skills`     | list[string]   | No       | Defaults to `[]` |
| `interests`  | list[string]   | No       | Defaults to `[]` |
| `coursework` | list[string]   | No       | Defaults to `[]` |
| `experience` | list[string]   | No       | Defaults to `[]` |
| `university` | string or null | No       | As the student entered it |
| `minor`      | string or null | No       |                  |
| `school`     | string         | No       | Echelon's school code; `"vt"` (default) for the beta |

---

### Opportunity

`backend/app/models/opportunity.py`

```json
{
  "id":               "opp-001",
  "title":            "Research Assistant",
  "organization":     "VT CS Department",
  "opportunity_type": "research",
  "description":      "Work on ML research.",
  "source_url":       "https://example.vt.edu/opp/001",
  "source_name":      "VT CS",
  "source_age":       null,
  "active":           true,
  "first_seen_at":    "2026-09-20T00:00:00Z",
  "last_seen_at":     "2026-09-20T00:00:00Z",

  "skills":           ["Python"],
  "interests":        ["AI"],
  "eligibility":      ["Undergraduate"],
  "majors":           ["Computer Science"],
  "class_years":      ["Sophomore", "Junior"],
  "school_restrictions": [],
  "eligibility_notes":   [],
  "degree_levels":       ["BS"],
  "work_authorization_requirements": [],
  "career_tracks":    [{"track": "ai_ml", "weight": 1.0}],
  "level":            "student",

  "location":         "Blacksburg, VA",
  "remote_status":    "in_person",
  "time_commitment":  "10 hrs/week",
  "compensation":     "Unpaid",
  "deadline":         "2026-12-01",
  "apply_url":        "https://example.vt.edu/apply/001",
  "contact_name":     null,
  "contact_email":    null
}
```

| Field              | Type                      | Required | Notes                                          |
|--------------------|---------------------------|----------|------------------------------------------------|
| `id`               | string                    | **Yes**  | Unique canonical identifier                     |
| `title`            | string                    | **Yes**  | Opportunity title                               |
| `organization`     | string                    | **Yes**  | Organization or sponsoring body                |
| `opportunity_type` | string                    | **Yes**  | internship, co-op, job, research, fellowship, scholarship, grant or program (set by classification; unclassified listings keep the source's value) |
| `description`      | string                    | **Yes**  | Opportunity description                         |
| `source_url`       | string                    | **Yes**  | Canonical link to opportunity listing          |
| `source_name`      | string or null            | No       | Origin source name                             |
| `source_age`       | string or null            | No       | Age / posting date indicator                   |
| `active`           | boolean                   | No       | Defaults to `true`                             |
| `first_seen_at`    | datetime or null          | No       | Ingestion timestamp                            |
| `last_seen_at`     | datetime or null          | No       | Refresh timestamp                              |
| `skills`           | list[string]              | No       | Defaults to `[]`                               |
| `interests`        | list[string]              | No       | Defaults to `[]`                               |
| `eligibility`      | list[string]              | No       | Defaults to `[]`                               |
| `majors`           | list[string]              | No       | Target majors                                  |
| `class_years`      | list[string]              | No       | Eligible academic standings                    |
| `school_restrictions` | list[string]           | No       | College/school constraints                     |
| `eligibility_notes`| list[string]              | No       | Explanatory eligibility criteria               |
| `degree_levels`    | list[string]              | No       | Target degrees (BS, MS, PhD)                   |
| `work_authorization_requirements` | list[string] | No    | Visa / work authorization                      |
| `career_tracks`    | list[CareerTrackAffinity] | No       | AI-classified track weights; IDs from `backend/app/services/career_taxonomy.py` |
| `level`            | string or null            | No       | student, entry_level or experienced; null until classified |
| `location`         | string or null            | No       | Campus or geographic location                  |
| `remote_status`    | string or null            | No       | `remote`, `hybrid`, or `in_person`             |
| `time_commitment`  | string or null            | No       | Hours per week                                 |
| `compensation`     | string or null            | No       | e.g. Unpaid, Paid, Stipend                     |
| `deadline`         | string or null            | No       | ISO 8601 date string                           |
| `apply_url`        | string or null            | No       | Verified application link                      |
| `contact_name`     | string or null            | No       | Never fabricated - only authentic data         |
| `contact_email`    | string or null            | No       | Never fabricated - only authentic data         |
