"""Tests for POST /api/ai/recommendations. The OpenAI client is faked: no network, no key needed."""
from types import SimpleNamespace

import openai

try:  # openai 3.x ships its own httpx2; older SDKs use httpx
    import httpx2 as httpx
except ImportError:
    import httpx
import pytest

from app import create_app
from schemas import SongCandidates, SongRecommendations
from services import ai_service

SEED = {"name": "Mr. Brightside", "artist": "The Killers", "genre": "Rock", "year": 2003}


def song(name, artist="Some Artist", year=2004, bpm=120):
    return {"name": name, "artist": artist, "year": year, "genre": "Indie Rock", "bpm": bpm,
            "reasons": ["similar energy"], "blurb": "A fitting pick."}


def candidates(n=10):
    """n distinct songs by n distinct artists, best match first."""
    return {"songs": [song(f"Song {i}", f"Artist {i}") for i in range(n)]}


def five():
    return candidates(5)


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
        parsed = None if self.refusal else SongCandidates.model_validate(self.payload)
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
    fc = fake(payload=candidates())
    r = post(client, {"seed": SEED, "note": "more upbeat"})
    assert r.status_code == 200
    songs = r.get_json()["songs"]
    assert [s["name"] for s in songs] == [f"Song {i}" for i in range(5)]  # best five, in order
    assert isinstance(songs[0]["year"], int) and isinstance(songs[0]["bpm"], int)
    sent = fc.calls[0]
    assert sent["response_format"] is SongCandidates
    assert "more upbeat" in sent["messages"][1]["content"]
    assert "BPM" in sent["messages"][0]["content"]  # the prompt asks the model to weigh tempo


def test_ai_output_can_be_saved_to_the_database(client, fake):
    """The point of the DTO: every field it allows passes the Sprint 2 save validation."""
    fake(payload=candidates())
    s = post(client).get_json()["songs"][0]
    saved = client.post("/api/songs", json={k: s[k] for k in ("name", "artist", "year", "genre")})
    assert saved.status_code == 201


@pytest.mark.parametrize("body", [
    {}, {"seed": {}}, {"seed": {"name": "x"}}, {"seed": {"name": " ", "artist": "a"}},
    {"seed": {"name": "x", "artist": "a", "year": "abc"}},
    {"seed": SEED, "note": "n" * 201}, ["not", "an", "object"],
    {"seed": SEED, "exclude": [{"name": "only a name"}]},
    {"seed": SEED, "exclude": [{"name": "x", "artist": "y"}] * 61},
])
def test_bad_request_is_400_and_never_calls_the_ai(client, fake, body):
    fc = fake(payload=candidates())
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
    fc = FakeClient(payload={"songs": [song("Only one")]})  # 1 song, not 5-10
    monkeypatch.setattr(ai_service, "_client", lambda: fc)
    r = post(client)
    assert r.status_code == 502 and "malformed" in r.get_json()["error"]


def test_seed_song_is_dropped_from_the_results(client, fake):
    payload = candidates()
    payload["songs"][1] = song("mr. brightside", "THE KILLERS")
    fake(payload=payload)
    names = [s["name"] for s in post(client).get_json()["songs"]]
    assert "mr. brightside" not in names and names == ["Song 0", "Song 2", "Song 3", "Song 4", "Song 5"]


def test_songs_already_seen_this_session_are_never_returned(client, fake):
    fc = fake(payload=candidates())
    seen = [{"name": "song 0", "artist": "ARTIST 0"}, {"name": "Song 2", "artist": "Artist 2"}]
    r = post(client, {"seed": SEED, "exclude": seen})
    names = [s["name"] for s in r.get_json()["songs"]]
    assert r.status_code == 200 and names == ["Song 1", "Song 3", "Song 4", "Song 5", "Song 6"]
    prompt = fc.calls[0]["messages"][1]["content"]
    assert "<already_seen>" in prompt and "- song 0 by ARTIST 0" in prompt


def test_songs_in_the_saved_playlist_are_never_returned(client, fake):
    fc = fake(payload=candidates())
    client.post("/api/songs", json={"name": "Song 0", "artist": "Artist 0"})
    names = [s["name"] for s in post(client).get_json()["songs"]]
    assert "Song 0" not in names and len(names) == 5
    assert "- Song 0 by Artist 0" in fc.calls[0]["messages"][1]["content"]


def test_only_one_song_per_artist_and_never_the_seed_artist(client, fake):
    payload = candidates()
    payload["songs"][1] = song("Another", "Artist 0")          # same artist as an earlier pick
    payload["songs"][2] = song("Seed Artist Deep Cut", "The Killers")
    fake(payload=payload)
    songs = post(client).get_json()["songs"]
    artists = [s["artist"] for s in songs]
    assert len(set(artists)) == 5 and "The Killers" not in artists and "Another" not in [s["name"] for s in songs]


def test_not_enough_new_songs_is_502(client, fake):
    fake(payload=candidates(5))  # all five already seen below
    seen = [{"name": f"Song {i}", "artist": f"Artist {i}"} for i in range(5)]
    r = post(client, {"seed": SEED, "exclude": seen})
    assert r.status_code == 502 and "new songs" in r.get_json()["error"]


@pytest.mark.parametrize("mutate", [
    lambda p: p["songs"].__setitem__(1, p["songs"][0]),                # duplicate song
    lambda p: p["songs"][0].__setitem__("year", 1492),                 # impossible year
    lambda p: p["songs"][0].__setitem__("bpm", 900),                   # impossible tempo
    lambda p: p["songs"][0].__setitem__("bpm", "120"),                 # wrong type (strict)
    lambda p: p["songs"][0].pop("bpm"),                                # missing field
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
        SongCandidates.model_validate(payload)


def test_candidates_accept_5_to_10_but_the_response_is_exactly_5():
    assert len(SongCandidates.model_validate(candidates(10)).songs) == 10
    for n in (4, 11):
        with pytest.raises(Exception):
            SongCandidates.model_validate(candidates(n))
    with pytest.raises(Exception):
        SongRecommendations.model_validate(candidates(6))
