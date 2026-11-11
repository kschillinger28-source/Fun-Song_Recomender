# Sprint 2 Report: Fun Song Recommender Backend

## Project Recap & API Surface

Fun Song Recommender lets a music fan search for a song they love, pick the right match, and swipe Pass or Save on five recommended songs. In Sprint 2 the saved playlist moved from browser memory to a Flask backend with a SQLite database, so saved songs survive refreshes and server restarts. The frontend in [`frontend/`](frontend/) talks to the backend with `fetch()`. Flask also serves the frontend, so the page and the API share one origin (`http://localhost:5000`).

**API contract** (all bodies are JSON; resource = a saved song):

| Method & path | Request body | Success | Errors |
| --- | --- | --- | --- |
| `GET /api/songs` | none | **200** `[song, ...]` ordered by id | none |
| `GET /api/songs/<id>` | none | **200** `song` | **404** unknown id |
| `POST /api/songs` | `{name*, artist*, album, genre, year, duration_ms, preview_url, artwork_url}` | **201** the new `song` with its generated `id` | **400** invalid or missing fields; **409** same name and artist already saved |
| `PATCH /api/songs/<id>` | `{favorite: true\|false}` | **200** the updated `song` | **400** missing or non-boolean `favorite`; **404** unknown id |
| `DELETE /api/songs/<id>` | none | **204** no content | **404** unknown id |
| `DELETE /api/songs` | none | **204** (clears the playlist) | none |
| any unhandled exception | | | **500** `{"error": "Internal server error"}` (no stack trace; details go to the server log) |

`*` required. Error responses look like `{"error": "Invalid song", "fields": {"name": "is required and cannot be blank"}}`. A `song` looks like:

```json
{"id": 1, "name": "Mr. Brightside", "artist": "The Killers", "album": "Hot Fuss", "genre": "Alternative",
 "year": 2004, "duration_ms": 222000, "preview_url": "https://...", "artwork_url": "https://...",
 "favorite": false, "saved_at": "2026-11-11T01:26:23Z"}
```

Validation ([`backend/validation.py`](backend/validation.py)): text is stripped and length-limited, `year` must be an integer from 1000 to 2100 (a numeric string like `"2004"` is converted; booleans and junk are rejected), `duration_ms` a non-negative integer, URLs must start with `https://`, and `favorite` must be a real boolean. A body that isn't a JSON object is a 400.

## Database Schema

SQLite file `backend/songs.db`, created automatically from [`backend/schema.sql`](backend/schema.sql) on startup (raw SQL through Python's `sqlite3`, no ORM).

Table `songs`:

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | INTEGER | **PRIMARY KEY AUTOINCREMENT** |
| `name` | TEXT | NOT NULL, non-empty |
| `artist` | TEXT | NOT NULL, non-empty |
| `album` | TEXT | NOT NULL, default `''` |
| `genre` | TEXT | NOT NULL, default `''` |
| `year` | INTEGER | NULL allowed, 1000 to 2100 |
| `duration_ms` | INTEGER | NULL allowed, >= 0 |
| `preview_url` | TEXT | NOT NULL, default `''` |
| `artwork_url` | TEXT | NOT NULL, default `''` |
| `favorite` | INTEGER | NOT NULL, 0 or 1 (exposed as a JSON boolean) |
| `saved_at` | TEXT | NOT NULL, defaults to the current UTC time |
| | | **UNIQUE** (`name`, `artist`), case-insensitive |

## How to Run & Test

1. Clone the repo and enter the backend: `git clone <repo-url> && cd Fun-Song_Recomender/backend`
2. Install dependencies: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
3. Start the server: `python app.py`, then open **http://localhost:5000**. (On macOS, AirPlay Receiver can occupy port 5000 and answer `403`; run `PORT=5001 python app.py` and open `http://localhost:5001` instead, or turn off AirPlay Receiver in System Settings.)
4. Test the workflow: search for a song, pick it, click **Find similar songs**, and Save a few cards. Open **My Playlist**, mark one as a favorite (heart) and remove another. Press `Ctrl+C` in the terminal, start the server again, and reload: the playlist is unchanged. To check validation and codes directly, run `pytest` in `backend/` (22 tests), or use curl, for example `curl -i -X POST localhost:5000/api/songs -H 'Content-Type: application/json' -d '{"name": ""}'` returns `400`. `python seed.py` adds three sample songs.

## AI Usage Log & Reflection

I used Claude Code (an AI coding assistant), and it wrote most of the Sprint 2 code: the Flask app, the SQL schema, the validation rules, the pytest suite, and the `fetch()` code in `app.js`. I gave it the Sprint 2 requirements and my existing Sprint 1 frontend, then ran, tested, and reviewed the results myself. Things it caught or got wrong: the first version of the save flow in `app.js` didn't wait for the server, so the "You've seen all five picks" count could be one short after the last card, and Claude fixed that by making the app wait for the last save; on macOS port 5000 is taken by AirPlay Receiver, which answered my first test request with a 403, so the port can now be set with `PORT`. I chose `409 Conflict` for duplicate saves (instead of a generic 400) and `204` for both delete routes, and I can explain each route, column, and status code above.

**Persistence reflection:** I did not build the JSON-file stage (Path B), but the problems it would have had are the ones SQLite handles for me. With a JSON file I would have to assign IDs by hand (and avoid reusing one after a delete), rewrite the whole file for every change, and risk two requests overwriting each other or a crash leaving a half-written file. SQLite gives me `AUTOINCREMENT` IDs, single-row INSERT/UPDATE/DELETE statements, constraints (such as the unique song check) that the database enforces itself, and transactions that keep the data intact across restarts.
