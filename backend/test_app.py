import pytest

from app import create_app

SONG = {"name": "  Mr. Brightside ", "artist": "The Killers", "year": "2004", "duration_ms": 222000}


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(db_path):
    return create_app(db_path).test_client()


def test_list_empty(client):
    r = client.get("/api/songs")
    assert r.status_code == 200 and r.get_json() == []


def test_create_returns_201_with_id_and_clean_types(client):
    r = client.post("/api/songs", json=SONG)
    body = r.get_json()
    assert r.status_code == 201
    assert body["id"] == 1
    assert body["name"] == "Mr. Brightside"  # whitespace stripped
    assert body["year"] == 2004 and isinstance(body["year"], int)  # "2004" -> int
    assert body["favorite"] is False


@pytest.mark.parametrize("payload", [
    {}, {"name": "x"}, {"name": "  ", "artist": "a"}, {"name": 5, "artist": "a"},
    {"name": "x", "artist": "a", "year": "abc"}, {"name": "x", "artist": "a", "year": True},
    {"name": "x", "artist": "a", "year": 99999},
    {"name": "x", "artist": "a", "duration_ms": -1},
    {"name": "x", "artist": "a", "preview_url": "javascript:alert(1)"},
    ["not", "an", "object"],
])
def test_create_rejects_bad_payloads(client, payload):
    r = client.post("/api/songs", json=payload)
    assert r.status_code == 400
    assert "error" in r.get_json() and r.get_json()["fields"]


def test_create_rejects_non_json_body(client):
    assert client.post("/api/songs", data="nope", content_type="text/plain").status_code == 400


def test_duplicate_is_409(client):
    assert client.post("/api/songs", json=SONG).status_code == 201
    r = client.post("/api/songs", json={"name": "mr. brightside", "artist": "THE KILLERS"})
    assert r.status_code == 409


def test_get_one_and_404(client):
    client.post("/api/songs", json=SONG)
    assert client.get("/api/songs/1").status_code == 200
    assert client.get("/api/songs/99").status_code == 404


def test_patch_favorite(client):
    client.post("/api/songs", json=SONG)
    r = client.patch("/api/songs/1", json={"favorite": True})
    assert r.status_code == 200 and r.get_json()["favorite"] is True
    assert client.patch("/api/songs/1", json={"favorite": "yes"}).status_code == 400
    assert client.patch("/api/songs/1", json={}).status_code == 400
    assert client.patch("/api/songs/99", json={"favorite": True}).status_code == 404


def test_delete_one_and_clear(client):
    client.post("/api/songs", json=SONG)
    client.post("/api/songs", json={"name": "B", "artist": "b"})
    assert client.delete("/api/songs/1").status_code == 204
    assert client.delete("/api/songs/1").status_code == 404
    assert client.delete("/api/songs").status_code == 204
    assert client.get("/api/songs").get_json() == []


def test_ids_are_not_reused(client):
    client.post("/api/songs", json=SONG)
    client.delete("/api/songs/1")
    assert client.post("/api/songs", json=SONG).get_json()["id"] == 2


def test_data_survives_restart(db_path):
    create_app(db_path).test_client().post("/api/songs", json=SONG)
    restarted = create_app(db_path).test_client()  # a brand-new app on the same file
    songs = restarted.get("/api/songs").get_json()
    assert [s["name"] for s in songs] == ["Mr. Brightside"]


def test_unknown_api_route_is_json_404(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and "error" in r.get_json()


def test_wrong_method_is_json_405(client):
    r = client.put("/api/songs")
    assert r.status_code == 405 and "error" in r.get_json()


def test_unhandled_exception_is_500_without_trace(db_path):
    app = create_app(db_path)

    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret detail")

    r = app.test_client().get("/api/boom")
    assert r.status_code == 500
    assert r.get_json() == {"error": "Internal server error"}
