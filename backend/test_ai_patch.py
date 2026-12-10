"""AI endpoint tests that mock the OpenAI SDK with unittest.mock.patch.

`OpenAI` is patched where ai_service imports it, so no request ever leaves the machine:
the tests run offline, need no real key, and cost $0.00. Unlike test_ai.py, which swaps out
`_client()`, these also cover how the client is built from OPENAI_API_KEY.
"""
import os
from types import SimpleNamespace
from unittest.mock import patch

import openai
import pytest

try:  # openai 3.x ships its own httpx2; older SDKs use httpx
    import httpx2 as httpx
except ImportError:
    import httpx

from app import create_app
from schemas import SongCandidates

SEED = {"name": "Mr. Brightside", "artist": "The Killers", "genre": "Rock", "year": 2003}
FAKE_KEY = {"OPENAI_API_KEY": "sk-test-not-a-real-key"}


def completion(n=10):
    """What client.chat.completions.parse returns: n distinct, valid candidate songs."""
    parsed = SongCandidates.model_validate({"songs": [
        {"name": f"Song {i}", "artist": f"Artist {i}", "year": 2004, "genre": "Indie Rock",
         "bpm": 120 + i, "reasons": ["similar energy"], "blurb": "A fitting pick."}
        for i in range(n)
    ]})
    message = SimpleNamespace(parsed=parsed, refusal=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def openai_request():
    return httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db").test_client()


def recommend(client):
    return client.post("/api/ai/recommendations", json={"seed": SEED})


@patch.dict(os.environ, FAKE_KEY)
@patch("services.ai_service.OpenAI")
def test_mocked_llm_success_returns_five_songs(mock_openai, client):
    mock_openai.return_value.chat.completions.parse.return_value = completion()

    r = recommend(client)

    assert r.status_code == 200
    songs = r.get_json()["songs"]
    assert len(songs) == 5 and songs[0]["name"] == "Song 0"
    # The client is built from the env key, and the call asks for the Pydantic schema.
    mock_openai.assert_called_once()
    assert mock_openai.call_args.kwargs["api_key"] == FAKE_KEY["OPENAI_API_KEY"]
    parse = mock_openai.return_value.chat.completions.parse
    parse.assert_called_once()
    assert parse.call_args.kwargs["response_format"] is SongCandidates


@patch.dict(os.environ, FAKE_KEY)
@patch("services.ai_service.OpenAI")
def test_mocked_llm_timeout_is_504(mock_openai, client):
    mock_openai.return_value.chat.completions.parse.side_effect = openai.APITimeoutError(
        request=openai_request()
    )

    r = recommend(client)

    assert r.status_code == 504
    assert "took too long" in r.get_json()["error"]


@patch.dict(os.environ, FAKE_KEY)
@patch("services.ai_service.OpenAI")
def test_mocked_llm_rate_limit_is_429(mock_openai, client):
    mock_openai.return_value.chat.completions.parse.side_effect = openai.RateLimitError(
        "slow down", response=httpx.Response(429, request=openai_request()), body=None
    )

    assert recommend(client).status_code == 429


@patch.dict(os.environ, FAKE_KEY)
@patch("services.ai_service.OpenAI")
def test_mocked_llm_refusal_is_502(mock_openai, client):
    refused = SimpleNamespace(parsed=None, refusal="I can't help with that.")
    mock_openai.return_value.chat.completions.parse.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=refused)]
    )

    r = recommend(client)

    assert r.status_code == 502
    assert "error" in r.get_json()


@patch.dict(os.environ, {"OPENAI_API_KEY": ""})
@patch("services.ai_service.OpenAI")
def test_missing_key_is_503_and_never_builds_a_client(mock_openai, client):
    r = recommend(client)

    assert r.status_code == 503
    mock_openai.assert_not_called()
