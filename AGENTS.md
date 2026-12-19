# Project Instructions

Single source of truth for every coding agent working in this repo.

## Product

Echelon is swipe-style opportunity discovery for Virginia Tech students of all majors.
Students sign in, upload a resume and enter interests; the backend parses the profile with Gemini,
ranks opportunities for them, and the iOS app shows them as cards to swipe and save.

## Stack and architecture

- iOS: UIKit + SwiftUI, Firebase Auth. Sends the Firebase ID token as `Authorization: Bearer <token>`.
- Backend: Python 3.13, FastAPI, Pydantic, uv, Gemini (`google-genai`), Firebase Admin SDK, Postgres (psycopg 3). Databricks code remains only as legacy.

```
iOS (UIKit + SwiftUI, Firebase Auth) --Bearer ID token--> FastAPI --> Gemini
                                                                  --> Postgres
```

The frontend must never access Gemini or the database directly.

## Rules

- All secrets come from environment variables.
- Never commit `.env`.
- Never fabricate opportunity data, application links, recruiter names, or contact information.
- API responses must use Pydantic models.
- External provider logic belongs in `backend/app/services/`.
- Route files should remain thin. Business logic and provider-specific logic must not live in route handlers.
- Cross-service orchestration belongs in a dedicated application/service layer, not in provider services.
- Write tests for non-trivial logic.
- Do not edit unrelated files.
- Read `docs/API_CONTRACTS.md` before changing response formats. It is the iOS ↔ backend contract.
- Never rename or change an existing environment variable without coordinating the change.
- Never modify another integration's service files unless the current task explicitly requires it.
- Before modifying shared configuration, API contracts, dependencies, models, or app initialization,
  inspect existing implementations and avoid breaking other integrations.

### Public repo

This repo is public; anything pushed is exposed, even if later removed.
- Never commit secrets, `.env`, real user data, resumes, or service-account JSON.
- `ios/EchelonTestRun/Echelon/GoogleService-Info.plist` may only hold the bundle-restricted iOS key for `echelon-prod`.
- Each developer gets their own keys from the `echelon-prod` Google Cloud / Firebase project (ID `echelon-prod-706c0`).
  Keys are never shared in chat or committed.

### Persistence (Postgres)

- All persistence goes through module-level functions in `app/services/postgres_service.py`
  (`save_student_profile`, `get_active_opportunities`, `save_swipe`, ...). Queries are parameterized (`%s`), never string-formatted values.
- Schema changes are new numbered files in `backend/app/db/migrations/` (`0002_....sql`). Never edit a migration
  that has been merged; they run once each, in order, at app startup.
- No new Databricks code. `databricks_service.py`, `/test/databricks`, `scripts/seed_opportunities.py` and
  `scripts/migrate_databricks_schema.py` are legacy and unused by the app.

## Commands

All backend commands run from `backend/` (where `pyproject.toml` and `uv.lock` live).

```bash
uv sync                                                   # install deps
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
uv run pytest                                             # all tests (testpaths=tests, pythonpath=.)
uv run pytest tests/test_swipes.py::test_name -v          # one test
# Postgres integration tests (skipped unless TEST_DATABASE_URL is set; they WIPE that database):
docker run --rm -d --name echelon-test-db -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:16-alpine
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres uv run pytest tests/test_postgres_service.py
uv run python scripts/run_ingestion.py --source all --max-items 25   # scrape -> filter -> Gemini classify -> upsert (live providers)
# --source defaults to vt, which yields only ~1 listing; `simplify` is SimplifyJobs (tech internships);
# `boards` is the employer job boards (~200 early-career US postings); `all` runs every source in that order,
# and --max-items keeps the first N, so run `--source boards --max-items 250` on its own. Saves every 10 items.
# After a run, listings that a fully fetched source (SimplifyJobs, each job board) no longer lists are marked
# inactive (`postgres_service.deactivate_missing_opportunities`); a failed or empty fetch deactivates nothing.
# Each saved batch is also embedded (gemini-embedding-001) when its listing text is new or changed.
# Listings already stored with career tracks and a level are not re-classified, so raising --max-items only
# spends Gemini calls on new ones. Classification retries 429/503 (waiting Google's suggested delay); on a daily
# quota error it saves the rest unclassified and says to re-run after midnight Pacific.
# On Openship, run it from the api service's Terminal with nohup so a dropped session doesn't kill it:
#   nohup .venv/bin/python scripts/run_ingestion.py --source all --max-items 25 > /tmp/ingest.log 2>&1 &
```

No linter or formatter is configured. The iOS app opens in Xcode via `ios/EchelonTestRun/Echelon.xcodeproj` (scheme `EchelonTestRun`).

## Deploy (Openship Cloud)

- Openship deploys the root `docker-compose.yml` as a service stack; every push to `main` redeploys.
  - `api`: built from `backend/Dockerfile` (Python 3.13-slim, `uv sync --frozen --no-install-project --no-dev`,
    `uvicorn app.main:app` on port 8000). Public domain on.
  - `db`: `postgres:16-alpine`, internal only (reachable as `db:5432` from `api`), volume `db-data`.
- `POSTGRES_PASSWORD` is a secret in Openship's Shared environment: letters and numbers only, since it is embedded in `DATABASE_URL`.
- `GOOGLE_API_KEY` and `FIREBASE_CREDENTIALS_JSON` are secrets on the `api` service (Environment tab, service override).
  After changing env vars, use Deployments → Redeploy dropdown → **Refresh env** (no rebuild).
- Database data does not survive a rebuild unless Openship backups are on.
- Keep `backend/.dockerignore` excluding `.venv` and `.env`. Don't switch the Openship project to a framework preset
  (FastAPI preset runs on the bare host) or Static mode.
- Local: `POSTGRES_PASSWORD=...` in the root `.env`, then `docker compose up --build` from the repo root.

## Backend layering (`backend/app/`)

- `api/`: thin routers registered in `main.py`. User-facing routes depend on `api/deps.py:get_current_user`,
  which verifies the Firebase token; the user's ID is `current_user["uid"]` (Firebase UID = student ID everywhere).
  `/health`, `/test/postgres` and `/test/databricks` are unauthenticated. The API does not serve `/test/gemini`;
  the Gemini check is the separate local-only `backend/local_gemini.py` app (see README, "Check Gemini locally").
- `services/`: module-level functions, not classes (except `FirebaseService`). Callers do
  `from app.services import postgres_service` and call `postgres_service.get_student_profile(uid)`.
  - Provider services `gemini_service.py`, `postgres_service.py`, `firebase.py` (and legacy `databricks_service.py`) must not import or instantiate each other.
  - Orchestrators combine providers: `recommendation_service.py`, `echelon_agent_service.py`,
    `ingestion_service.py`, `candidate_retrieval.py`, `profile_service.py` (resume parse for review, profile save),
    `account_service.py` (`DELETE /api/profile`: `postgres_service.delete_student_data`, then the Firebase user via
    `FirebaseService.delete_user`). A new per-student table must be added to `_STUDENT_DATA_TABLES` in `postgres_service`.
    `career_taxonomy.py`, `eligibility_engine.py`, `feed_filters.py`, `matching.py`, `profile_normalizer.py` and `vocab_service.py` are pure logic.
  - `career_taxonomy` holds the all-majors career tracks, opportunity types and levels that
    `gemini_service.classify_opportunity` assigns at ingestion. Track IDs are stored on listings and preferences: add, never rename.
  - `vocab_service` powers `GET /api/vocab/{skills|majors|minors}` (onboarding suggestions) from bundled data:
    O*NET names with occupation counts, and `app/data/vt_majors.txt` / `vt_minors.txt` (rebuild with
    `scripts/build_vt_programs.py`). Acronyms are only taken from O*NET entries used by ≥5 occupations, so
    ordinary words aren't mistaken for obscure products (e.g. "cats" is not a skill).
  - `profile_normalizer` standardizes skills/coursework conservatively (spelling, capitalization, course-code format,
    duplicates; unknown items kept as written) using `app/data/onet_software_skills.txt` (O*NET, CC BY 4.0, see
    `app/data/README.md`; rebuild with `scripts/build_skill_vocab.py`) and `SKILL_ALIASES`.
  - Firebase auth must not contain recommendation logic.
- `models/`: Pydantic domain models (`StudentProfile`, `Opportunity`, `CareerPreferences`, `Swipe`, recommendation types). `schemas/`: request/response wrappers.
- `ingestion/`: source adapters (`BaseSourceAdapter.fetch_opportunities()`) and quality filters (`filters.py`: duplicates, apply links, title and
  organization; listings from every field pass). `ingestion_service.run_ingestion_pipeline` runs `simplify_jobs.py`, `virginia_tech.py` and
  `job_boards.py` (Greenhouse, Lever and Ashby boards listed in `app/data/job_boards.json`; keeps early-career US postings); `web_scraper.py` is only
  used by `scripts/simulate_pipeline.py` and tests.
- `core/config.py` is the single `Settings` source; `app/config.py` re-exports it. Settings load the **repo-root** `.env`.
- Unused stubs: top-level `/ingestion`, `/src`, and `backend/src`.

## Recommendation pipeline (`GET /api/opportunities/recommendations`)

`recommendation_service.get_recommendations`:
1. Load `StudentProfile` and `CareerPreferences`. Missing profile → `StudentProfileNotFoundError` (404); missing preferences → defaults.
2. Vector matching (`gemini-embedding-001`, 768 dims): `_listing_similarities` embeds the student's
   `matching.profile_text` only when its hash changed (stored on `student_profiles`), then
   `candidate_retrieval.listing_similarities` takes cosine similarity against all embedded active listings, held
   in an in-memory matrix that reloads only when `get_opportunity_embeddings_version` changes. Any failure, an
   empty profile, or no embedded listings falls back to heuristic-only ranking.
3. `candidate_retrieval.score_candidates(limit=30, similarities=..., exclude_ids=swiped)`: every active opportunity
   (`get_active_opportunities` has no cap by default; swiped ones are left out in SQL), minus ones the student already swiped, expired deadlines, `INELIGIBLE` ones and those the student's work modes and
   locations rule out (`feed_filters.FeedFilter`: same US state, remote vs on-site read from the location text,
   unreadable locations kept), those outside the student's role types, and those above their level (experienced, or
   entry-level before the graduation year is at most next year, unless `include_above_level`; unknown types/levels kept), scored on career-track affinity, skill overlap, interest overlap and a picked city. With similarities, ranks by
   `match_value` = similarity + heuristic nudge (0.01/point, capped at 0.05); unembedded listings go last. Ties: newest
   `first_seen_at` first. Returns `ScoredCandidate`s that keep the matched tracks, skills, interests and similarity.
4. By default (`GEMINI_RERANK_ENABLED` unset/false) there are no generation calls: `explain_candidate` turns each
   `ScoredCandidate` into a card. `score` is `matching.similarity_to_score(match_value)` (piecewise-linear `SCORE_ANCHORS`,
   0.55 → 25, 0.65 → 75, capped at 97)
   or, without vectors, the heuristic mapped to 0-100; both follow the ranking order. `match_reason`,
   `matched_traits`, `career_track_fit` and `gaps` come only from real overlaps; with no overlap, similarity ≥ 0.62
   says "Closely related to your background: {the listing's main career track}.", otherwise "Open {type} at {organization}."
   With `GEMINI_RERANK_ENABLED=true`, `gemini_service.rerank_opportunities` reranks and writes explanations instead
   (one `gemini-3.8-flash` call per feed load).
5. Re-attach eligibility status and notes, truncate to `limit`.

Agent chat (`POST /api/agent/chat`) loads context, calls `gemini_service.chat_agent`, and persists any
`updated_preferences`; those preferences feed track weighting in retrieval.

## Persistence: Postgres

`postgres_service` uses a psycopg 3 connection pool built lazily from `DATABASE_URL` (rows come back as dicts).
Tables: `student_profiles`, `career_preferences`, `opportunities`, `swipes`, `saved_opportunities`, plus
`schema_migrations`. List fields are `TEXT[]`, `career_tracks` is `JSONB`, upserts use `ON CONFLICT`.
Opportunity upserts keep `first_seen_at` and `created_at`; swipes and saves reference `opportunities(id)`.
`opportunities` and `student_profiles` also hold `embedding` (`REAL[]`, unit length), `embedding_model`,
`embedding_hash` (sha256 of the embedded text) and `embedded_at` (migration `0002_embeddings.sql`).
`student_profiles` also has `university`, `minor`, `school`; `career_preferences` has `work_modes` (`0003`).
`opportunities.level` (`0005`) is `student`, `entry_level` or `experienced`, NULL until classified.
On startup (`main.py` lifespan) `run_migrations()` waits up to 30s for the database, then applies pending files
under an advisory lock. Without `DATABASE_URL` the app still starts, and persistence calls raise `PostgresServiceError`.
`GET /test/postgres` reports whether the API can reach the database.

## Environment variables

Read by `core/config.py` from the process environment or the repo-root `.env`. `.env.example` mirrors this table. Never commit values.

| Variable | Required? | Purpose | Where to get it |
|---|---|---|---|
| `GOOGLE_API_KEY` | For Gemini features | Gemini API key used by `gemini_service` | `echelon-prod` Cloud console → APIs & Services → Credentials (Gemini-restricted key) |
| `FIREBASE_CREDENTIALS_PATH` | For authenticated routes | Path to a service-account JSON **outside the repo**; unset → Application Default Credentials | Firebase console → Project settings → Service accounts → Generate new private key (`firebase-adminsdk-fbsvc@echelon-prod-706c0...`) |
| `FIREBASE_CREDENTIALS_JSON` | For authenticated routes on hosts without a key file (Openship) | The service-account key's JSON, or base64 of it (one line, easier to paste). Takes precedence over `FIREBASE_CREDENTIALS_PATH`; never logged | Same key as `FIREBASE_CREDENTIALS_PATH`; on Openship set it as a secret on the `api` service |
| `POSTGRES_PASSWORD` | For `docker compose` / Openship | Password for the `db` service; letters and numbers only | Generate one; team password manager ("Echelon Postgres (Openship)") |
| `DATABASE_URL` | For persistence | Postgres connection string read by `postgres_service`. Set by `docker-compose.yml` for `api` (`postgresql://echelon:...@db:5432/echelon`); for local `uv run` point it at your own Postgres | n/a (local: your dev container) |
| `DATABRICKS_CONFIG_PROFILE` | Legacy, unused by the app | Profile name in `~/.databrickscfg` | Databricks workspace (not in `echelon-prod`) |
| `DATABRICKS_WAREHOUSE_ID` | Legacy, unused by the app | SQL warehouse ID | Databricks workspace |
| `DATABRICKS_CATALOG` | Legacy, unused by the app | Unity Catalog name | Databricks workspace |
| `DATABRICKS_SCHEMA` | Legacy, unused by the app | Schema name | Databricks workspace |
| `GEMINI_API_KEY` | Optional | Fallback when `GOOGLE_API_KEY` is unset; read from the **shell env only** (see Gotchas) | Same key as `GOOGLE_API_KEY` |
| `GEMINI_RERANK_ENABLED` | Optional | `true` turns on Gemini reranking of the feed (default off; costs one Gemini call per feed load) | n/a |
| `APP_NAME`, `DEBUG` | Optional | FastAPI title and debug flag (defaults `Echelon Backend`, `false`) | n/a |
| `GEMINI_GENERATIVE_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIMENSION` | Optional, unused | Read into Settings but unused: code hardcodes `gemini-3.8-flash`, and `gemini-3.5-flash-lite` for classification (`CLASSIFICATION_MODEL`) | n/a |
| `DATABRICKS_HOST`, `DATABRICKS_AI_SEARCH_ENDPOINT`, `DATABRICKS_AI_SEARCH_INDEX` | Optional, unused | Read into Settings, never used (host comes from the profile) | n/a |

## Testing conventions

- Tests never call live providers. Patch at the module path the code looks up, e.g.
  `mocker.patch("app.services.postgres_service.get_opportunity", ...)` (pytest-mock).
  Postgres integration tests are the exception: they need `TEST_DATABASE_URL` (see Commands) and skip without it.
- Bypass auth with `app.dependency_overrides[get_current_user] = lambda: {"uid": "..."}`; clear it afterward.
- `conftest.py` provides a `client` fixture (`TestClient(app)`).

## Gotchas

- **Gemini key**: use `GOOGLE_API_KEY`. `gemini_service._get_client` falls back to `os.environ["GEMINI_API_KEY"]`,
  which `.env` does not populate for the server (pydantic-settings doesn't export to `os.environ`). Don't rename either.
- **`.env` leaks into tests**: `tests/test_config.py` expects `GEMINI_API_KEY` and `DATABRICKS_HOST` unset, so leave them out of `.env`.
- **Process-env-only vars**: `GOOGLE_APPLICATION_CREDENTIALS` / `GOOGLE_CLOUD_PROJECT` (used by Firebase ADC) are not read from `.env`; prefer `FIREBASE_CREDENTIALS_PATH` (local) or `FIREBASE_CREDENTIALS_JSON` (hosts).
- **Token clock skew**: Openship's clock has run ~9s behind Google's, which made fresh ID tokens fail with
  "Token used too early". `FirebaseService.verify_token` allows `TOKEN_CLOCK_SKEW_SECONDS = 30`.
- **iOS backend URL** comes from the `API_BASE_URL` build setting (both Debug and Release:
  `https://echelon-api.opsh.io`), exposed as Info.plist `APIBaseURL` and read by `APIService.resolveBaseURL`.
  For a local backend, set an `API_BASE_URL` environment variable in your Xcode scheme (Debug builds only; don't commit
  scheme changes). `Info.plist` still has an ATS exception for an old LAN IP.
- **iOS calls an endpoint the backend lacks**: `POST /api/chat` (fallback).
- iOS mixes UIKit (`Controllers/`, `MainFloatingTabBarController` is the tab shell) and SwiftUI (`Views/`).
  Firebase is configured in `EchelonApp.swift` (`FirebaseApp.configure()` from `GoogleService-Info.plist`).
- `GoogleService-Info.plist` is often locally modified; don't commit changes to it casually.
- iOS onboarding state (`hasCompletedOnboarding`) and data live in UserDefaults, which a reinstall clears (the Firebase
  sign-in survives in the Keychain). When signed in without that flag, `OnboardingGateView` asks `GET /api/profile/me`:
  a profile skips onboarding and is loaded, 404 starts onboarding, other errors offer Try Again. Local data belongs to
  one account (`MatchStore.claimLocalData`, called from `AuthService.signedIn`); another account signing in clears it.
- iOS keeps the full `StudentProfile` on the device (UserDefaults). The Profile tab's `MatchStore.syncProfileWithBackend`
  decodes `GET /api/profile/me` as `BackendProfile` and merges it with `StudentProfile.merging`: backend values win for
  the fields it stores, and device-only fields (name, GPA, degree, pay target, resume file) are kept. If the backend
  lacks the device's work modes or locations, the app saves the profile again.
- Trust code and `docs/API_CONTRACTS.md` over other docs; `docs/BACKEND_HANDOFF_TODOS.md` lists work iOS already expects.

## iOS UI copy and design

- Copy is part of the design. Write it from the student's side, in active voice and plain conversational words:
  buttons name what they do ("Save profile", not "Submit"), and every empty, error and loading state says what
  happened and what the student can do next (the feed's "all caught up" and Try Again states are the model).
- Prefer native iOS patterns (navigation, sheets, SF Symbols, system fonts and colors) over web-style layouts;
  students expect the app to behave like other iPhone apps.
- Keep each screen to one focal element and cut decoration that doesn't help a student decide or act.
  Animate in response to what the student does (swipes, taps, saves), not on every appearance.
- Support Dynamic Type, VoiceOver labels on icon-only buttons, dark mode, and Reduce Motion; a screen isn't done
  until it reads correctly at a large text size.

## In progress / planned

Product direction and the TestFlight beta scope are in [docs/SCOPE.md](docs/SCOPE.md).

- Current status and the ordered next steps are in `docs/SCOPE.md` §2 and §9 (updated 2026-12-06).
- Postgres is the live store (~26 listings on Openship so far; ingestion is run by hand from the `api` Terminal).
  Legacy Databricks code (`databricks_service`, its tests, `/test/databricks`, the `databricks-sdk` dependency) is
  still to be removed.
- The Gemini key is on the free tier (20 resume parses/day on `gemini-3.8-flash`, 15 classifications/min). Enable
  billing before real resumes are used.
- The sample cards and demo login are gone. The feed shows an empty ("all caught up") or error state instead;
  never add sample or placeholder opportunities back.
- Listings are tagged with all-majors career tracks, a type and a level (1.31). Students still get career tracks only
  from the agent chat, so feed ranking relies on embeddings. A paid-only filter waits for listings with pay data.
- Gemini rerank is off by default (`GEMINI_RERANK_ENABLED`). Keep feeds working with zero Gemini calls.
- Applications: `POST /api/opportunities/{id}/apply` stores one row per student and listing in `applications`
  (migration `0004`, status `applied`; `interviewing`/`offer`/`rejected` are allowed but nothing sets them yet).
  `GET /api/saved` returns `applications` with the matches; the Matches screen merges them (`MatchSync.merge`) so
  Applied survives a reinstall, and re-sends applications the backend missed. Removing a match deletes it and its
  application on the backend (`DELETE /api/saved/{id}`).
- App Store launch work (Sign in with Apple, deployment, privacy manifest) is tracked in `AUTH_AND_DEPLOYMENT_ROADMAP.md`.
- No refresh limit (removed from iOS too). The backend excludes every listing the student has swiped (either
  direction, `postgres_service.get_swiped_opportunity_ids`), so each load brings new cards; the app shows "Load More"
  after a batch and "all caught up" when nothing is left. A basic per-user API rate limit is still to do.
- Onboarding is resume-first (3 steps: upload → review → preferences). `POST /api/profile/parse` returns a
  `ParsedResume` for review and never saves; the app saves the reviewed profile with `POST /api/profile` (major and
  graduation year required). If parsing fails (503 when Gemini is busy or out of quota) or there's no resume, the
  review step opens empty for manual entry. Reusable editor: `Views/Common/ChipGroupEditor.swift`, with
  `EntryValidation`: skills are checked against `/api/vocab/skills` (suggestions, "Did you mean…?", unknown entries
  need "Add anyway"), coursework accepts course codes and asks about names, locations use MapKit search or "Remote".
  Major/minor use `ProgramField` (VT's official list, or "Keep it anyway"). If the vocab call fails, entries are
  accepted so students aren't blocked. Profile Settings still uses its own simple editors. The Profile tab's
  resume re-import saves explicitly after parsing.
- The AI chat is off for the beta: `FeatureFlags.aiChatEnabled = false` (`ios/.../Models/FeatureFlags.swift`) hides
  the Chats tab and the detail screen's AI Advisor; the match score/reason card stays. `POST /api/agent/chat` still
  works. AI coaching comes after the beta.
- `POST /api/profile` stores `university`, `minor` and `school` (`'vt'`) on `student_profiles`, and the student's
  work modes and locations on `career_preferences` (`work_modes`, `preferred_locations`, migration
  `0003_profile_preferences.sql`); `GET /api/profile/me` returns them as `ProfileResponse`. The agent chat can add
  locations but never removes any or changes work modes, role types or the level toggle. They filter the feed (see
  Recommendation pipeline, step 3). Role types (`preferred_role_types`, keys of `career_taxonomy.ROLE_TYPE_CHOICES`)
  and `include_above_level` (migration `0006`) are set in onboarding step 3 and Profile Settings (`RoleTypeLevelPicker`).
- Planned, not built: resume PDFs stored in Firebase Storage (per-UID path, backend-only access, pointer in Postgres;
  needs the Blaze plan).
