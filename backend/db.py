"""SQLite access: one connection per request, schema created on startup."""
import sqlite3
from pathlib import Path

from flask import current_app, g

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "songs.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"


def get_db():
    """Return this request's connection, opening it on first use."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row  # rows behave like dicts
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path):
    """Create the tables if they don't exist yet. Safe to call on every start."""
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA_PATH.read_text())
    conn.close()
