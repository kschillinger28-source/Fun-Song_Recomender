"""Tests for POST /api/ai/recommendations. The OpenAI client is faked: no network, no key needed."""
from types import SimpleNamespace

import openai

try:  # openai 3.x ships its own httpx2; older SDKs use httpx
    import httpx2 as httpx
except ImportError:
    import httpx
import pytest

from app import create_app
from schemas import SongRecommendations
from services import ai_service

SEED = {"name": "Mr. Brightside", "artist": "The Killers", "genre": "Rock", "year": 2003}


def song(name, artist="Artist " + "X", year=2004):
    return {"name": name, "artist": artist, "year": year, "genre": "Indie Rock",
            "reasons": ["similar energy"], "blurb": "A fitting pick."}


def five(**overrides):
    return {"songs": [song(f"Song {i}", f"Artist {i}") for i in range(5)]} | overrides


class FakeClient:
    """Stands in for openai.OpenAI: returns `payload` parsed through the real DTO, or raises `error`."""

    def __init__(self, payload=None, error=None, refusal=None):
        self.payload, self.error, self.refusal = payload, error, refusal
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        parsed = None if self.refusal else SongRecommendations.model_validate(self.payload)
        message = SimpleNamespace(parsed=parsed, refusal=self.refusal)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db").test_client()


@pytest.fixture
def fake(monkeypatch):
    def install(**kwargs):
        fc = FakeClient(**kwargs)
        monkeypatch.setattr(ai_service, "_client", lambda: fc)
        return fc
    return install


def post(client, body=None):
    return client.post("/api/ai/recommendations", json=body if body is not None else {"seed": SEED})


def _req():
    return httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


def test_success_returns_five_typed_songs(client, fake):
    fc = fake(payload=five())
    r = post(client, {"seed": SEED, "note": "more upbeat"})
    assert r.status_code == 200
    songs = r.get_json()["songs"]
    assert len(songs) == 5 and isinstance(songs[0]["year"], int)
    sent = fc.calls[0]
    assert sent["response_format"] is SongRecommendations
    assert "more upbeat" in sent["messages"][1]["content"]


def test_ai_output_can_be_saved_to_the_database(client, fake):
    """The point of the DTO: every field it allows passes the Sprint 2 save validation."""
    fake(payload=five())
    s = post(client).get_json()["songs"][0]
    saved = client.post("/api/songs", json={k: s[k] for k in ("name", "artist", "year", "genre")})
    assert saved.status_code == 201


@pytest.mark.parametrize("body", [
    {}, {"seed": {}}, {"seed": {"name": "x"}}, {"seed": {"name": " ", "artist": "a"}},
    {"seed": {"name": "x", "artist": "a", "year": "abc"}},
    {"seed": SEED, "note": "n" * 201}, ["not", "an", "object"],
])
def test_bad_request_is_400_and_never_calls_the_ai(client, fake, body):
    fc = fake(payload=five())
    r = client.post("/api/ai/recommendations", json=body)
    assert r.status_code == 400 and r.get_json()["fields"]
    assert fc.calls == []


def test_non_json_body_is_400(client):
    assert client.post("/api/ai/recommendations", data="x", content_type="text/plain").status_code == 400


def test_missing_api_key_is_503(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    r = post(client)
    assert r.status_code == 503 and "OPENAI_API_KEY" in r.get_json()["error"]


@pytest.mark.parametrize("error, status", [
    (openai.APITimeoutError(request=_req()), 504),
    (openai.APIConnectionError(request=_req()), 502),
    (openai.RateLimitError("slow down", response=httpx.Response(429, request=_req()), body=None), 429),
    (openai.AuthenticationError("bad key", response=httpx.Response(401, request=_req()), body=None), 502),
    (openai.InternalServerError("boom", response=httpx.Response(500, request=_req()), body=None), 502),
])
def test_provider_failures_map_to_http_codes(client, fake, error, status):
    fake(error=error)
    r = post(client)
    assert r.status_code == status
    body = r.get_json()
    assert set(body) == {"error"} and "sk-" not in body["error"]


def test_refusal_is_502(client, fake):
    fake(refusal="I can't help with that")
    assert post(client).status_code == 502


def test_malformed_model_output_is_502(client, monkeypatch):
    """The SDK raises pydantic.ValidationError when the reply does not fit the schema."""
    fc = FakeClient(payload={"songs": [song("Only one")]})  # 1 song, not 5
    monkeypatch.setattr(ai_service, "_client", lambda: fc)
    r = post(client)
    assert r.status_code == 502 and "malformed" in r.get_json()["error"]


def test_seed_song_in_the_results_is_rejected(client, fake):
    payload = five()
    payload["songs"][2] = song("mr. brightside", "THE KILLERS")
    fake(payload=payload)
    assert post(client).status_code == 502


@pytest.mark.parametrize("mutate", [
    lambda p: p["songs"].__setitem__(1, p["songs"][0]),                # duplicate song
    lambda p: p["songs"][0].__setitem__("year", 1492),                 # impossible year
    lambda p: p["songs"][0].__setitem__("year", "2004"),               # wrong type (strict)
    lambda p: p["songs"][0].__setitem__("reasons", []),                # empty reasons
    lambda p: p["songs"][0].__setitem__("name", "   "),                # blank title
    lambda p: p["songs"][0].__setitem__("blurb", "x" * 500),           # over length
    lambda p: p["songs"][0].__setitem__("extra", "field"),             # unexpected field
])
def test_dto_rejects_bad_shapes(mutate):
    payload = five()
    mutate(payload)
    with pytest.raises(Exception):
        SongRecommendations.model_validate(payload)
