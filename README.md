# Echelon

Swipe-style opportunity discovery for Virginia Tech students of all majors. Originally built at VTHacks 2026.

Students sign in, upload a resume and add interests. Echelon builds a profile from them and shows
internships, research, jobs and campus opportunities as cards to swipe right to save or left to pass.

## App Preview

<p align="center">
  <img src="docs/images/discover.png" width="30%" />
  <img src="docs/images/discover-match.png" width="30%" />
  <img src="docs/images/discover-pass.png" width="30%" />
</p>

<p align="center">
  <img src="docs/images/opportunity-details.png" width="30%" />
  <img src="docs/images/matches.png" width="30%" />
  <img src="docs/images/profile.png" width="30%" />
</p>

## How it works

```
iOS app (UIKit + SwiftUI, Firebase Auth) --Bearer ID token--> FastAPI backend --> Gemini (resume parsing, ranking)
                                                                              --> Postgres
```

- **iOS** (`ios/`): UIKit + SwiftUI app. Users sign in with Firebase Auth, and every API call sends the Firebase ID token.
- **Backend** (`backend/`): Python 3.13 + FastAPI. Verifies the token, parses resumes with Gemini, and ranks opportunities
  from listings collected by an ingestion pipeline.

The app never talks to Gemini or the database directly.

## Run the backend

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env        # fill in your own keys; see the env-var table in AGENTS.md
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Or run the API and Postgres together with Docker (set `POSTGRES_PASSWORD` in `.env` first):

```bash
docker compose up --build   # from the repo root; `docker compose ps` shows the API's local port
```

Check `http://localhost:8000/health` returns `{"status": "ok"}`. Run the tests with `uv run pytest` (no `.env` needed).

### Check Gemini locally

The API does not serve `/test/gemini`. To check Gemini locally, run the separate
diagnostic from `backend/` and send the request from a second terminal. Each
successful check uses Gemini quota. Stop the diagnostic with Ctrl+C afterward.

```bash
uv run uvicorn local_gemini:app --host 127.0.0.1 --port 8001 --no-proxy-headers
curl -H "X-Local-Diagnostic: 1" http://127.0.0.1:8001/test/gemini
```

## Run the iOS app

Needs a Mac with Xcode.

1. Open `ios/EchelonTestRun/Echelon.xcodeproj` and pick the `EchelonTestRun` scheme.
2. The app uses the deployed backend (`https://echelon-api.opsh.io`) by default. To use a local backend in a Debug
   build, add an `API_BASE_URL` environment variable under Product → Scheme → Edit Scheme → Run → Arguments, e.g.
   `http://localhost:8000` for the Simulator or `http://<your LAN IP>:8000` for a physical iPhone.
3. Build and run (`Cmd + R`).

## Docs

- [AGENTS.md](AGENTS.md): setup details, environment variables, architecture and project rules (for people and coding agents).
- [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md): the iOS ↔ backend API contract.

Never commit `.env`, keys or service-account files. This repo is public.

## Credits

Skill spelling standardization is built with O\*NET data: the O\*NET 31.0 Database by the U.S. Department of
Labor, Employment and Training Administration (USDOL/ETA), used under the
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license and modified (see `backend/app/data/README.md`).
O\*NET® is a trademark of USDOL/ETA.
