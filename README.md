# Fun Song Recommender

Search for a song you love, confirm the match, and swipe through five AI-picked recommendations. Save the ones you like to a playlist that persists in a database.

| Layer | Technology |
| --- | --- |
| Frontend | Vanilla HTML/CSS/JS in [`frontend/`](frontend/), no build step |
| Backend | Flask + SQLite in [`backend/`](backend/), served from one origin |
| AI | OpenAI structured outputs validated by Pydantic |
| Song data | iTunes Search API (album art, 30-second previews) |

## Quick start

```bash
git clone <repo-url> && cd Fun-Song_Recomender
cp .env.example .env            # then put your key in .env: OPENAI_API_KEY=sk-...
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python app.py                   # http://localhost:5000  (PORT=5001 python app.py on macOS if 5000 is taken)
```

Run the tests (no API key or network needed): `cd backend && pytest`

## Project layout

```
backend/
  app.py            Flask app factory, songs CRUD routes, static frontend
  routes/ai.py      POST /api/ai/recommendations
  services/         ai_service.py: the one OpenAI call and its error handling
  schemas/          Pydantic DTOs for the AI request and response
  validation.py     Validation for saved songs
  db.py, schema.sql SQLite access and schema
  test_app.py       API tests for songs
  test_ai.py        API tests for the AI endpoint (faked OpenAI client)
frontend/           index.html, app.js, style.css, offline fallback recommender
SPRINT1.md  SPRINT2.md  SPRINT3.md   Sprint reports
```

See [`SPRINT3.md`](SPRINT3.md) for the AI design, API contract and test instructions.
