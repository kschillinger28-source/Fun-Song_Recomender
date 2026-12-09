"""Pydantic DTOs for the AI recommendation feature.

`SongCandidates` is the contract for what the LLM may return. It is passed to the OpenAI SDK as
`response_format`, so the model is constrained to this shape, and the SDK validates the reply
against it again before our code sees it. The service then filters the candidates down to the
final `SongRecommendations` (exactly five) that the API returns.

Length limits use validators instead of `Field(max_length=...)` on purpose: they are enforced
by Pydantic here but are not copied into the JSON Schema sent to OpenAI, which keeps that
schema inside the subset strict structured outputs supports. Limits mirror validation.py so
every accepted song can be saved to the database without a 400.
"""
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

DECK_SIZE = 5           # songs shown to the user
MAX_CANDIDATES = 10     # songs the model is asked for, so the server can drop repeats and still keep 5
MAX_EXCLUDED = 60
MAX_TEXT = 300      # same cap validation.py applies to saved songs
MAX_REASON = 40
MAX_BLURB = 220
MAX_NOTE = 200


def _bounded(max_len: int):
    """Strip whitespace, then require 1..max_len characters."""

    def check(value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        if len(value) > max_len:
            raise ValueError(f"must be at most {max_len} characters")
        return value

    return AfterValidator(check)


ShortText = Annotated[str, _bounded(MAX_TEXT)]
Reason = Annotated[str, _bounded(MAX_REASON)]
Blurb = Annotated[str, _bounded(MAX_BLURB)]


# ---- Request (what the browser sends) ------------------------------------------------
class SeedSong(BaseModel):
    """The song the user picked on the search screen."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: ShortText
    artist: ShortText
    album: str = Field(default="", max_length=MAX_TEXT)
    genre: str = Field(default="", max_length=MAX_TEXT)
    year: int | None = Field(default=None, ge=1000, le=2100)


class SeenSong(BaseModel):
    """A song the user has already been shown this session; it must not be recommended again."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: ShortText
    artist: ShortText


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    seed: SeedSong
    exclude: list[SeenSong] = Field(default_factory=list, max_length=MAX_EXCLUDED)
    note: str = Field(default="", max_length=MAX_NOTE)  # optional free-text mood / preference


# ---- Response (what the LLM must produce) --------------------------------------------
class RecommendedSong(BaseModel):
    """One recommended track. Every field is required, which strict mode needs anyway."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: ShortText
    artist: ShortText
    year: int = Field(ge=1900, le=date.today().year + 1)
    genre: ShortText
    bpm: int = Field(ge=40, le=220)  # the model's estimate of the original track's tempo
    reasons: list[Reason] = Field(min_length=1, max_length=3)
    blurb: Blurb


class _DistinctSongs(BaseModel):
    """Shared rule: no song appears twice (same name and artist, ignoring case)."""

    songs: list[RecommendedSong]

    @model_validator(mode="after")
    def no_duplicates(self):
        keys = [(s.name.casefold(), s.artist.casefold()) for s in self.songs]
        if len(set(keys)) != len(keys):
            raise ValueError("songs must be distinct")
        return self


class SongCandidates(_DistinctSongs):
    """What the LLM returns: 5 to 10 candidates, best match first. The server filters these down."""

    model_config = ConfigDict(extra="forbid", strict=True)

    songs: list[RecommendedSong] = Field(min_length=DECK_SIZE, max_length=MAX_CANDIDATES)


class SongRecommendations(_DistinctSongs):
    """What the API returns to the browser: exactly five distinct songs."""

    model_config = ConfigDict(extra="forbid", strict=True)

    songs: list[RecommendedSong] = Field(min_length=DECK_SIZE, max_length=DECK_SIZE)
