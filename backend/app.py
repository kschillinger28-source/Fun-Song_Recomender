"""Fun Song Recommender backend: a small JSON API over SQLite, plus the static frontend.

Run:  python app.py   ->  http://localhost:5000
"""
import logging
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import db
from routes.ai import bp as ai_bp
from validation import validate_new_song, validate_song_update

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
load_dotenv(ROOT_DIR / ".env")  # OPENAI_API_KEY etc.; real environment variables take precedence
log = logging.getLogger(__name__)


def row_to_song(row):
    """Convert a database row into the JSON shape the client sees (favorite -> real boolean)."""
    song = dict(row)
    song["favorite"] = bool(song["favorite"])
    return song


def error(message, status, fields=None):
    body = {"error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def create_app(database=None):
    app = Flask(__name__, static_folder=None)
    app.config["DATABASE"] = str(database or db.DEFAULT_DB_PATH)
    db.init_db(app.config["DATABASE"])
    app.teardown_appcontext(db.close_db)

    app.register_blueprint(ai_bp)

    # ---- Routes ---------------------------------------------------------
    @app.get("/api/songs")
    def list_songs():
        rows = db.get_db().execute("SELECT * FROM songs ORDER BY id").fetchall()
        return jsonify([row_to_song(r) for r in rows]), 200

    @app.get("/api/songs/<int:song_id>")
    def get_song(song_id):
        row = db.get_db().execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()
        if row is None:
            return error(f"Song {song_id} not found", 404)
        return jsonify(row_to_song(row)), 200

    @app.post("/api/songs")
    def create_song():
        song, errors = validate_new_song(request.get_json(silent=True))
        if errors:
            return error("Invalid song", 400, errors)

        conn = db.get_db()
        try:
            cur = conn.execute(
                """INSERT INTO songs (name, artist, album, genre, year, duration_ms, preview_url, artwork_url)
                   VALUES (:name, :artist, :album, :genre, :year, :duration_ms, :preview_url, :artwork_url)""",
                song,
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return error(f'"{song["name"]}" by {song["artist"]} is already in your playlist', 409)

        row = conn.execute("SELECT * FROM songs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(row_to_song(row)), 201

    @app.patch("/api/songs/<int:song_id>")
    def update_song(song_id):
        changes, errors = validate_song_update(request.get_json(silent=True))
        if errors:
            return error("Invalid update", 400, errors)

        conn = db.get_db()
        cur = conn.execute(
            "UPDATE songs SET favorite = ? WHERE id = ?", (int(changes["favorite"]), song_id)
        )
        conn.commit()
        if cur.rowcount == 0:
            return error(f"Song {song_id} not found", 404)
        row = conn.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()
        return jsonify(row_to_song(row)), 200

    @app.delete("/api/songs/<int:song_id>")
    def delete_song(song_id):
        conn = db.get_db()
        cur = conn.execute("DELETE FROM songs WHERE id = ?", (song_id,))
        conn.commit()
        if cur.rowcount == 0:
            return error(f"Song {song_id} not found", 404)
        return "", 204

    @app.delete("/api/songs")
    def clear_songs():
        conn = db.get_db()
        conn.execute("DELETE FROM songs")
        conn.commit()
        return "", 204

    # ---- Frontend (same origin as the API, so no CORS setup is needed) ---
    @app.get("/")
    def index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/<path:filename>")
    def frontend_file(filename):
        if filename.startswith("api/"):
            return error("Not found", 404)
        return send_from_directory(FRONTEND_DIR, filename)

    # ---- Errors: always JSON, never a stack trace ------------------------
    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        return error(exc.description or exc.name, exc.code)

    @app.errorhandler(Exception)
    def handle_unexpected(exc):
        log.exception("Unhandled error: %s", exc)
        return error("Internal server error", 500)

    return app


# Module-level app for production WSGI servers, e.g. on Render: waitress-serve --port=$PORT app:app
app = create_app()

if __name__ == "__main__":
    # Default 5000 per the assignment. On macOS, AirPlay Receiver also uses 5000; set PORT=5001 if so.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
