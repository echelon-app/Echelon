# Echelon: TestFlight Beta Scope

Product scope for the TestFlight beta (target: very early spring semester 2027). Revise it before the public
App Store launch. Repo rules and facts live in [AGENTS.md](../AGENTS.md); the API contract is in
[API_CONTRACTS.md](API_CONTRACTS.md); App Store work is in [AUTH_AND_DEPLOYMENT_ROADMAP.md](../AUTH_AND_DEPLOYMENT_ROADMAP.md).

## 1. What Echelon is

Students find opportunities scattered across career sites, department pages, job boards and email lists, and
most tools are built for one kind of student (usually CS). Echelon puts them in one place as cards: a student
signs in, uploads a resume, picks the kinds of roles they want, and swipes through opportunities ranked for
them. It covers internships, entry-level and experienced roles, research and campus programs, from anywhere.

- **Who it's for:** every Virginia Tech student, any major, in the beta. After the beta, other Virginia schools
  (UVA, JMU), then wider.
- **Matching is not applying:** swiping right saves an opportunity to Matches as *Not applied*. It becomes
  *Applied* when the student taps Apply. Swiping left passes.
- **What it never does:** invent listings, links, recruiters or contact details. Every card is a real listing
  from a real source.

## 2. Current state (updated 2026-12-06)

| Area | Done | Missing for the beta |
|---|---|---|
| Auth | Firebase Auth (email, phone, Google); backend verifies ID tokens (30s clock-skew tolerance); credentials on Openship via `FIREBASE_CREDENTIALS_JSON`; demo login removed | Sign in with Apple; phone test numbers |
| Onboarding & profile | Resume-first 3-step flow (upload → review → preferences); parse returns a reviewable `ParsedResume` and never saves; skills/courses standardized (O\*NET); suggestions and checks for skills, VT majors/minors, course codes, places | Role types, paid-only, above-level toggles; stored resume PDF (Firebase Storage); Profile Settings still uses older editors |
| Feed | Gemini reranking off by default; vector matching (`gemini-embedding-001`) + heuristic nudge; swiped listings excluded; "Load More" / "all caught up"; no refresh limit; sample cards removed | Type, level and paid filters (work mode and location done); per-user API rate limit; score scale tuning; less repetitive reasons |
| Swipes & matches | `POST /api/swipes`, `/api/saved`; Matches screen; applications stored on the backend (1.27) | Interviewing / offer / rejected stages the student sets by hand |
| Content | SimplifyJobs + 1 VT page; classification on `gemini-3.5-flash-lite` with retries, quota handling, reuse; embeddings at ingestion; ~26 listings on Openship | Many more listings; non-tech sources (VT departments, public feeds); type/level tags; all-majors taxonomy |
| Notifications | | APNs, device tokens, daily deadline / new-match job |
| AI chat | `POST /api/agent/chat`; chat on the detail screen and Chats tab, hidden for the beta by `FeatureFlags.aiChatEnabled` (1.28) | |
| Infra | Postgres on Openship (migrations at startup); HTTPS at `https://echelon-api.opsh.io`; iOS URL from build config; secrets on Openship | Gemini billing; DB backups; custom domain; remove legacy Databricks code |

## 3. Beta goals and success metrics

- **Cohort:** about 25–50 VT students across several majors, invited through TestFlight.
- **When:** very early spring semester 2027, after finals.
- **Team:** Sam directing coding agents; a teammate joins later. Tasks must be small and well specified.

| Metric | What it means | How we measure it |
|---|---|---|
| Weekly return rate | Testers come back each week to swipe | Share of testers with at least one swipe per week (swipe timestamps) |
| Match quality | Cards feel relevant to the tester's major | Right-swipe rate, plus a survey question on relevance |
| Applications made | Echelon leads to real applications | Count of apply events per tester |
| Qualitative feedback | What to fix before launch | Survey link in the app, plus a few tester interviews |

## 4. Beta scope (must-have)

Each item lists what "done" means.

### 4.1 Foundations
- **Postgres port.** All persistence runs on Postgres behind the existing module-level functions
  (`save_student_profile`, `get_active_opportunities`, `save_swipe`, ...). Done when no request touches Databricks
  and the tests pass against the new implementation.
- **Remove sample data.** `OpportunityCard.mockDeck`, the `MatchStore` fallback deck and `signInDemo` are gone.
  Done when an empty or failing backend shows an empty or error state, never sample cards.
- **Gemini reorder off by default.** Done when the feed returns ranked cards with zero Gemini calls.
- **Backend URL per build.** The iOS backend URL comes from the build configuration (debug vs. release), and
  release points at the HTTPS Openship domain.

### 4.2 Profile and onboarding
- **All-majors taxonomy.** Career tracks cover every VT college, not just tech. Done when a student in any
  major gets relevant tracks from onboarding and resume parsing.
  The taxonomy and listing classification are done (1.31); students don't get tracks yet.
- **Preferences in onboarding:** role types (internship, entry-level, experienced, research, campus program),
  locations (including remote), whether to show roles above their level, a paid-only toggle, and skills.
  Editable later in Profile settings.
  Role types and "show roles above my level" done in 1.35; the paid-only toggle waits for listings with pay data.
- **School field** on the profile (VT for the beta), so other schools can be added later without a migration.
- **Resume PDF stored** in Firebase Storage (`echelon-prod`), one path per UID. iOS uploads the PDF to the API as
  today; only the backend reads and writes the bucket (security rules deny all client access). Postgres keeps the
  pointer (file path, upload date) on the profile. Requires the Blaze plan. Done when re-uploading replaces the file
  and deleting the account removes it.

### 4.3 Feed
- **Preference filtering and scoring:** type, location, level and paid filters applied before scoring. Type and level done in
  1.35 (work mode and location in 1.24).
- **Hide swiped cards:** an opportunity the student has swiped never comes back in the feed.
- **No refresh cap:** students can refresh as often as they like. When nothing is left, the app shows a
  "you're caught up" screen. Remove the refreshes-remaining label and counter in iOS.
- **Per-user API rate limit** to stop abuse (a generous request limit per minute), returning 429.

### 4.4 Content
- **New sources:** more VT department and college pages (research, scholarships, campus programs) and at least one
  public feed beyond SimplifyJobs that covers non-tech roles.
  Employer job boards (Greenhouse, Lever, Ashby; 21 employers in `backend/app/data/job_boards.json`) were added in 1.32:
  early-career US roles including finance, legal, sales, marketing and operations, though the employers are mostly
  tech and finance companies. Most healthcare, government and consumer employers use Workday or Taleo instead.
- **Tags:** every opportunity has a type, a level and a location (or remote), so the feed filters work.
  Type and level are set by classification at ingestion (1.31).
- **All-majors filter:** replace the tech-only filter with one that keeps quality rules but allows every field.
  Done in 1.30.
- **Target before launch:** a working number of active, non-expired listings outside tech (to be agreed; see
  open questions). Every listing has a real apply link.
- **Handshake / VT Career Services:** pursue a partnership or data export. Don't scrape it, and don't let it block the beta.

### 4.5 Application tracking
- `POST /api/opportunities/{id}/apply` records an application and moves the match from *Not applied* to *Applied*.
- Optional later stages (*Interviewing*, *Offer*, *Rejected*) the student can set by hand.
- Done when the status survives reinstalling the app (stored on the backend, not only on the device).

### 4.6 Notifications
- Push notifications through APNs. iOS asks permission after onboarding and registers its device token with the backend.
- A daily backend job sends:
  - deadline reminders for matched opportunities the student hasn't applied to (for example 3 days before), and
  - a "new strong matches" alert when new listings score highly for the student (at most one a day).
- Students can turn each kind off in Settings.

### 4.7 Account and privacy
- `DELETE /api/profile` deletes the profile, preferences, swipes, applications, device tokens and the resume PDF.
  Done when iOS "Delete account" also deletes the Firebase user.
- Privacy policy and support URL covering accounts, phone numbers, resume storage and AI processing.
- `PrivacyInfo.xcprivacy` declaring collected data (email, phone number, user ID, resume contents).
- Sign in with Apple (App Store Guideline 4.8, since Google sign-in is offered).
- Phone auth test numbers for QA and the Simulator.

### 4.8 Beta operations
- TestFlight builds from an archived release build.
- A dedicated test account; its credentials are never in the repo.
- An in-app link to the feedback survey.

## 5. Out of scope for the beta
- **AI coaching.** The opportunity-detail AI chat is hidden behind a flag. The endpoint stays.
- **Refresh limits** (the old 3-per-hour design is dropped).
- **Schools other than VT** (the data model allows them, but no content or onboarding yet).
- **Android and web.**
- **Handshake as a dependency.**

## 6. After the beta
1. **AI coaching:** chat about one opportunity (fit, interview prep, tailoring the resume), using only that
   listing's real details and the student's stored resume.
2. **More schools:** UVA and JMU sources, school selection in onboarding, then wider rollout.
3. **Public App Store launch:** revise this scope with the beta results.
4. **Richer application tracking:** notes, reminders per stage.

## 7. Open questions and risks
- **Handshake access:** whether VT Career Services will share postings. Without it, non-tech coverage depends on
  VT pages and public feeds.
- **Enough non-tech content:** the minimum number of active listings per college before launch is undecided.
- **Gemini cost:** resume parsing and classification still call Gemini; keep the feed itself free of Gemini calls.
- **Firebase Blaze plan:** needed for Firebase Storage (and for phone sign-in beyond the free SMS limit).
- **Personal data:** resumes are personal data. Never commit test resumes or real user data to this public repo.
- **Data durability:** Openship Postgres data doesn't survive a rebuild unless backups are on. Turn backups on before testers sign up.
- **Notification fatigue:** too many pushes will hurt the weekly return rate; keep the caps.

## 8. Suggested order
1. Foundations (4.1)
2. Profile and onboarding (4.2) and the feed (4.3)
3. Content (4.4)
4. Application tracking (4.5)
5. Notifications (4.6)
6. Account and privacy (4.7)
7. Beta operations and the TestFlight release (4.8)

Break each step into tasks small enough for one agent session, numbered to match branch names (`sam/<n.m>-<slug>`).

## 9. Status and next steps (2026-12-06)

Merged and deployed through PR #17. Suggested order for the next sessions:

1. **Enable Gemini billing** on the `echelon-prod` key (+ a budget alert). The free tier allows 20 resume parses a
   day on `gemini-3.8-flash` and 15 classifications a minute, and free-tier content may be used by Google. Required
   before anyone's real resume is used. Estimated cost with reranking off: a few dollars a month.
2. **Fill the database:** run ingestion on Openship with a larger `--max-items` (see AGENTS.md → Commands). Then
   add non-tech sources (§4.4); SimplifyJobs is tech-only.
3. **PR "C": store preferences** (locations, work mode, minor, university, school) on the backend (done in 1.23),
   and use them as feed filters (done in 1.24: work mode and location). Type, level and paid filters wait for
   listings that carry those fields and for the onboarding toggles (§4.2).
4. **Application tracking:** `POST /api/opportunities/{id}/apply` and statuses (§4.5). Done in 1.27 except the
   hand-set later stages (needs a Matches screen control and an update endpoint).
5. **Account deletion:** `DELETE /api/profile` removing profile, swipes, saves (§4.7). Done in 1.26: the backend
   also deletes the Firebase user; applications, device tokens and the resume PDF join it when they exist.
6. **Hide the AI chat** behind a flag for the beta (§5). Done in 1.28.
7. **Notifications** (§4.6), **Sign in with Apple** and the **privacy manifest** (§4.7), **TestFlight** (§4.8).

Smaller follow-ups:
- Profile Settings: reuse `ChipGroupEditor`/`ProgramField`; show parse errors instead of failing silently.
- iOS guesses graduation year from class year with fixed years (`ParsedResumeData` decoding); make it relative or drop it.
- Tune the similarity → "% match" scale (top matches show 100%); make "Closely related…" reasons more specific.
  Done in 1.36 (re-measured on all-majors listings; badge capped at 97; reason names the listing's career track).
- Compare `gemini-3.5-flash-lite` vs `gemini-3.8-flash` for resume parsing once billing is on.
- Remove legacy Databricks code and the old LAN-IP ATS exception in `Info.plist`.
- Per-user API rate limit (§4.3); Openship DB backups.

