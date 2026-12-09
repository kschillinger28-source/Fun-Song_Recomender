"""Pydantic DTOs for the AI recommendation feature.

`SongRecommendations` is the contract for what the LLM may return. It is passed to the
OpenAI SDK as `response_format`, so the model is constrained to this shape, and the SDK
validates the reply against it again before our code ever sees it.

Length limits use validators instead of `Field(max_length=...)` on purpose: they are enforced
by Pydantic here but are not copied into the JSON Schema sent to OpenAI, which keeps that
schema inside the subset strict structured outputs supports. Limits mirror validation.py so
every accepted song can be saved to the database without a 400.
"""
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

DECK_SIZE = 5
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


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    seed: SeedSong
    note: str = Field(default="", max_length=MAX_NOTE)  # optional free-text mood / preference


# ---- Response (what the LLM must produce) --------------------------------------------
class RecommendedSong(BaseModel):
    """One recommended track. Every field is required, which strict mode needs anyway."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: ShortText
    artist: ShortText
    year: int = Field(ge=1900, le=date.today().year + 1)
    genre: ShortText
    reasons: list[Reason] = Field(min_length=1, max_length=3)
    blurb: Blurb


class SongRecommendations(BaseModel):
    """Exactly five distinct songs."""

    model_config = ConfigDict(extra="forbid", strict=True)

    songs: list[RecommendedSong] = Field(min_length=DECK_SIZE, max_length=DECK_SIZE)

    @model_validator(mode="after")
    def no_duplicates(self):
        keys = [(s.name.casefold(), s.artist.casefold()) for s in self.songs]
        if len(set(keys)) != len(keys):
            raise ValueError("songs must be distinct")
        return self
