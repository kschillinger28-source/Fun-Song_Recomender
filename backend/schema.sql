-- One table: songs the user saved to their playlist.
CREATE TABLE IF NOT EXISTS songs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL CHECK (length(name) > 0),
    artist       TEXT    NOT NULL CHECK (length(artist) > 0),
    album        TEXT    NOT NULL DEFAULT '',
    genre        TEXT    NOT NULL DEFAULT '',
    year         INTEGER CHECK (year IS NULL OR year BETWEEN 1000 AND 2100),
    duration_ms  INTEGER CHECK (duration_ms IS NULL OR duration_ms >= 0),
    preview_url  TEXT    NOT NULL DEFAULT '',
    artwork_url  TEXT    NOT NULL DEFAULT '',
    favorite     INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    saved_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    -- The same song can only be saved once (case-insensitive).
    UNIQUE (name COLLATE NOCASE, artist COLLATE NOCASE)
);
