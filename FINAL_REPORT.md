# Fun Song Recommender: Final Report

## 1. Project Overview & Repository Link

**Repository:** https://github.com/kschillinger28-source/Fun-Song_Recomender

**Live app:** https://fun-song-recomender.onrender.com (Render + Waitress, free tier: the first visit after a period of inactivity can take up to a minute while the server wakes up)

Finding new music usually means endless scrolling, or recommendations that keep repeating the same songs. Fun Song Recommender lets a listener search for a song they love, confirm the match, and swipe **Pass** or **Save** on five AI-picked recommendations while a 30-second preview plays. Saved songs go into a playlist stored in SQLite, so it survives page refreshes and server restarts.

## 2. System Architecture & Tech Stack

```
Browser (HTML/CSS/JS) --fetch()--> Flask REST API --SQL--> SQLite
  |                                  |
  +--> iTunes (art, previews)        +--> OpenAI (structured output -> Pydantic)
```

- **Frontend → Backend:** vanilla HTML/CSS/JS calls Flask with `fetch()`. Flask serves the API and the frontend on one origin, validates input and returns JSON errors.
- **Database:** SQLite (`sqlite3`, raw SQL), one `songs` table created from `schema.sql` on startup. A case-insensitive `UNIQUE(name, artist)` blocks duplicate saves.
- **AI + secrets:** one single-turn OpenAI call must return `SongCandidates` (5 to 10 ranked songs with name, artist, year, genre, BPM and reasons), a strict Pydantic schema. The server keeps the best five. `OPENAI_API_KEY` lives only in a git-ignored `.env` on the server.

## 3. Key Features & API Summary

- **Search, confirm, then get AI picks,** optionally steered by a note such as "more upbeat". Repeats and repeat artists are filtered out.
- **Swipe review** with a 30-second preview, estimated BPM and reasons. Nothing is saved until **Save**.
- **Playlist CRUD** (save, list, favorite, remove, clear), persisted in SQLite.
- **Failure handling:** empty input is rejected before any request is sent. If the AI is down, the UI offers **Try again** or **Use built-in picks**.

| Method | Path | Purpose | Status codes |
| --- | --- | --- | --- |
| GET | `/api/songs` | List songs | 200 |
| GET | `/api/songs/<id>` | Get one | 200, 404 |
| POST | `/api/songs` | Save | 201, 400, 409 (duplicate) |
| PATCH | `/api/songs/<id>` | Set `favorite` | 200, 400, 404 |
| DELETE | `/api/songs/<id>` | Remove | 204, 404 |
| DELETE | `/api/songs` | Clear all | 204 |
| POST | `/api/ai/recommendations` | AI picks | 200, 400, 429, 502, 503, 504 |

Invalid AI input gets a 400 before any AI call is made. Unhandled errors return a JSON 500, and stack traces stay in the server log.

## 4. How to Run Locally

1. `git clone https://github.com/kschillinger28-source/Fun-Song_Recomender.git && cd Fun-Song_Recomender`
2. `cp .env.example .env`, then set `OPENAI_API_KEY=sk-...` in `.env`.
3. `cd backend && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
4. `python app.py`. The database (`songs.db`) is created from `schema.sql` on first start. `python seed.py` adds sample songs.
5. Open http://localhost:5000. If macOS AirPlay holds port 5000, run `PORT=5001 python app.py` instead.
6. `pytest` runs 63 offline tests with OpenAI mocked (including via `unittest.mock.patch`), and GitHub Actions (`.github/workflows/ci.yml`) runs them on every push.
7. Deployment: Render runs `pip install -r backend/requirements.txt`, then `cd backend && waitress-serve --port=$PORT app:app`, with `OPENAI_API_KEY` set in Render's environment variables.

## 5. AI-Assisted Engineering Reflection

**What worked well.** I used Claude Code for most of the implementation. It was fastest at scaffolding routes, the schema, validation, Pydantic models, `fetch()` wiring, CSS and tests. That freed me to focus on design decisions (such as `409` for duplicates and treating model output as untrusted) and on testing the app myself.

**What AI got wrong, and how I caught it.**

- **Hallucinated tooling.** In Sprint 1 it assumed Spotify's recommendation endpoint and previews would work, and it guessed outdated Gemini model names. Neither worked, so I switched to iTunes previews and OpenAI structured outputs.
- **Wrong audio for unverifiable picks.** In code review I saw that when an AI pick was not on iTunes, it attached a *different* song by the same artist. Matching now requires the title and the artist, and an unmatched pick shows a "Not found on iTunes" warning.
- **Repeated recommendations.** Testing with a stub that returned the same five songs showed that variety could not rely on the prompt alone. `_select` in `ai_service.py` now enforces no repeats and one song per artist in code.

**Evolution from Sprint 1.** Sprint 1 was a frontend-only prototype with a hand-built 88-song catalog and a scoring function standing in for AI. Sprint 2 added the Flask API, SQLite and validation. The final version swapped the catalog for a guarded single-turn AI call and went beyond the templates with real previews, swiping, tempo-aware picks and an offline fallback.
