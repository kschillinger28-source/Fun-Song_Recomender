"""Turn raw client JSON into clean, correctly typed values (or a dict of errors)."""

MAX_TEXT = 300
MAX_URL = 1000
MAX_DURATION_MS = 24 * 60 * 60 * 1000


def _text(value, field, errors, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        errors[field] = "must be a string"
        return None
    value = value.strip()
    if required and not value:
        errors[field] = "is required and cannot be blank"
    elif len(value) > MAX_TEXT:
        errors[field] = f"must be at most {MAX_TEXT} characters"
    return value


def _int(value, field, errors, low, high):
    """Accept ints and numeric strings like "1999"; reject bools, floats, junk."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        errors[field] = "must be an integer"
        return None
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value.strip())
    if not isinstance(value, int):
        errors[field] = "must be an integer"
        return None
    if not low <= value <= high:
        errors[field] = f"must be between {low} and {high}"
        return None
    return value


def _url(value, field, errors):
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        errors[field] = "must be a string"
        return None
    value = value.strip()
    if not value.startswith("https://") or len(value) > MAX_URL or " " in value:
        errors[field] = "must be an https:// URL"
        return None
    return value


def validate_new_song(payload):
    """Return (clean_song, errors). `errors` is empty when the payload is valid."""
    errors = {}
    if not isinstance(payload, dict):
        return None, {"body": "must be a JSON object"}

    song = {
        "name": _text(payload.get("name"), "name", errors, required=True),
        "artist": _text(payload.get("artist"), "artist", errors, required=True),
        "album": _text(payload.get("album"), "album", errors),
        "genre": _text(payload.get("genre"), "genre", errors),
        "year": _int(payload.get("year"), "year", errors, 1000, 2100),
        "duration_ms": _int(payload.get("duration_ms"), "duration_ms", errors, 0, MAX_DURATION_MS),
        "preview_url": _url(payload.get("preview_url"), "preview_url", errors),
        "artwork_url": _url(payload.get("artwork_url"), "artwork_url", errors),
    }
    return song, errors


def validate_song_update(payload):
    """Only `favorite` (a real boolean) can be changed after a song is saved."""
    if not isinstance(payload, dict):
        return None, {"body": "must be a JSON object"}
    if "favorite" not in payload:
        return None, {"favorite": "is required"}
    if not isinstance(payload["favorite"], bool):
        return None, {"favorite": "must be true or false"}
    return {"favorite": payload["favorite"]}, {}
