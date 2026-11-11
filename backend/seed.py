"""Optional: put a few sample songs in the database so the playlist isn't empty.

Run:  python seed.py
"""
import db
from app import create_app

SAMPLES = [
    {"name": "Mr. Brightside", "artist": "The Killers", "album": "Hot Fuss", "genre": "Alternative", "year": 2004},
    {"name": "Take Me Out", "artist": "Franz Ferdinand", "album": "Franz Ferdinand", "genre": "Alternative", "year": 2004},
    {"name": "Float On", "artist": "Modest Mouse", "album": "Good News for People Who Love Bad News", "genre": "Alternative", "year": 2004},
]

app = create_app()
with app.app_context():
    conn = db.get_db()
    for s in SAMPLES:
        conn.execute(
            "INSERT OR IGNORE INTO songs (name, artist, album, genre, year) VALUES (:name, :artist, :album, :genre, :year)", s
        )
    conn.commit()
print(f"Seeded {len(SAMPLES)} songs into {app.config['DATABASE']}")
