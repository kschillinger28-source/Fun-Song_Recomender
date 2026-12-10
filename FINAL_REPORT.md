# Song Recommender: Final Report

## 1. Project Overview & Repository Link

**Repository:** https://github.com/kschillinger28-source/Fun-Song_Recomender

Finding new music usually means endless scrolling, or recommendations that keep repeating the same songs. Song Recommender lets a listener search for a song they already love, confirm the match, and then swipe **Pass** or **Save** on five AI-picked recommendations while a 30-second preview plays. Saved songs go into a playlist stored in SQLite, so it survives page refreshes and server restarts.

## 2. System Architecture & Tech Stack

```
Browser (HTML/CSS/JS)  --fetch()-->  Flask REST API  --SQL-->  SQLite (songs table)
   |                                      |
   |                                      +--one request-->  OpenAI (structured output,
   +--album art + previews-->  iTunes API                     validated by Pydantic)
```

| Layer | Technology | Role |
| --- | --- | --- |
| Frontend | Vanilla HTML/CSS/JS in `frontend/`, no build step | Search, swipe cards, playlist; calls the API with `fetch()` |
| Backend | Flask in `backend/`, serves the API and the frontend on one origin | Validation, CRUD routes, the AI endpoint, JSON error handling |
| Database | SQLite via Python `sqlite3` (raw SQL, no ORM) | One `songs` table, created from `schema.sql` on startup |
| AI service | OpenAI structured outputs + Pydantic | One single-turn call per request; no tools, no loops |
| Song data | iTunes Search API (browser-side) | Album art and 30-second previews; no key needed |

**Database.** `songs(id PK AUTOINCREMENT, name, artist, album, genre, year, duration_ms, preview_url, artwork_url, favorite 0/1, saved_at)` with `UNIQUE(name, artist)` (case-insensitive), so the database itself rejects duplicate saves.

**AI schema.** The model returns `SongCandidates` (5 to 10 ranked songs). Each `RecommendedSong` has `name`, `artist`, `year`, `genre`, `bpm`, `reasons[]` and `blurb`. The models are strict and forbid extra fields. The server then filters the candidates down to `SongRecommendations`, exactly five songs.

**Secret hygiene.** `OPENAI_API_KEY` lives in a local `.env` (git-ignored; `.env.example` is committed). It is read on the server only and never appears in client JavaScript or in error responses.

## 3. Key Features & API Summary

- **Search and confirm.** Debounced song search, with empty input rejected before any request is sent.
- **AI recommendations.** An optional free-text note (for example "more upbeat") steers the picks. The server asks the model for 10 ranked candidates and keeps the best 5. It drops the seed song, songs already shown or saved, and repeat artists.
- **Swipe review.** Each card shows an estimated BPM, reason tags and a short blurb. Nothing is written to the database until the user presses **Save**.
- **Playlist (CRUD).** Save, list, favorite, remove one and clear all, all persisted in SQLite.
- **Failure handling.** If the AI is unavailable, the UI offers **Try again** or **Use built-in picks** (a local, deterministic recommender).

| Method | Path | Purpose | Status codes |
| --- | --- | --- | --- |
| GET | `/api/songs` | List saved songs | 200 |
| GET | `/api/songs/<id>` | Get one song | 200, 404 |
| POST | `/api/songs` | Save a song | 201, 400 (invalid), 409 (duplicate) |
| PATCH | `/api/songs/<id>` | Set `favorite` | 200, 400, 404 |
| DELETE | `/api/songs/<id>` | Remove a song | 204, 404 |
| DELETE | `/api/songs` | Clear the playlist | 204 |
| POST | `/api/ai/recommendations` | AI picks for a seed song | 200; 400 (invalid input, no AI call made); 429 (rate limit); 503 (no key); 504 (timeout); 502 (provider failure or unusable output) |

Any unhandled exception returns `500 {"error": "Internal server error"}`. Stack traces go to the server log only.

## 4. How to Run Locally

1. Clone and enter the repo: `git clone https://github.com/kschillinger28-source/Fun-Song_Recomender.git && cd Fun-Song_Recomender`
2. Configure the key: `cp .env.example .env`, then edit `.env` so it reads `OPENAI_API_KEY=sk-...`
3. Create the environment and install dependencies: `cd backend && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
4. Start the app: `python app.py`. The database (`backend/songs.db`) is created automatically from `schema.sql` on first start. Optionally run `python seed.py` for three sample songs.
5. Open **http://localhost:5000**. On macOS, AirPlay Receiver can occupy port 5000; use `PORT=5001 python app.py` and open port 5001.
6. Run the tests (no API key or network needed): `pytest` runs 63 tests: 22 for the songs API and 41 for the AI endpoint, with the OpenAI client mocked (including with `unittest.mock.patch`), so they run offline at no cost. GitHub Actions (`.github/workflows/ci.yml`) runs the same suite on every push and pull request.

## 5. AI-Assisted Engineering Reflection

**What worked well.** I used Claude Code for most of the implementation. It was fastest at scaffolding: the Flask routes and SQL schema, the validation rules, the Pydantic models, the `fetch()` wiring, the CSS, and a pytest suite that covers every status code. That freed me to spend my time on design decisions (such as `409` for duplicates, `204` for deletes, and treating the model as untrusted input) and on running the app myself.

**What AI got wrong, and how it was caught.**
- **Hallucinated tooling (Sprint 1).** It assumed Spotify's recommendation endpoint and previews would work, and guessed outdated Gemini model names. Neither assumption held up, so the project moved to the iTunes Search API for previews and, later, an OpenAI structured-output call.
- **Wrong audio for an unverifiable pick.** Reviewing how the Sprint 1 matching code would handle an AI suggestion, I saw that when a recommended song was not found on iTunes, it attached a *different* song by the same artist, which would play the wrong audio for a made-up title. Matching now requires the title and the artist, and an unmatched pick shows a visible "Not found on iTunes" warning.
- **Repeated recommendations.** While testing with a stub that returned the same five songs for every search, I saw that variety could not depend on the model following instructions. The request now sends an already-seen list, and `_select` in `ai_service.py` enforces no repeats and one song per artist in code.

**Evolution from Sprint 1.** Sprint 1 was a frontend-only prototype: vanilla JS with a hand-built 88-song catalog and a scoring function (genre, style tags, era, energy) standing in for AI. Sprint 2 added the Flask REST API, the SQLite database, validation, and persistence across restarts. The final phase replaced the catalog with a single-turn AI call, with layered guardrails: structured outputs, strict Pydantic validation, server-side business rules, and an iTunes check on the client. Every failure maps to a specific HTTP status with a safe message. Beyond the course templates, the app adds real audio previews, a swipe workflow, tempo-aware recommendations, and a deterministic fallback when the AI is unavailable.
