"""What a company does and would bid on. Everything the matching rules use lives here."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from functools import cache
from importlib import resources
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
# What a contract is for, as grades.work() words it. Kept as text, since contracts leave the data.
Example = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)]
MOST_EXAMPLES = 40
Status = Literal["small", "8a", "hubzone", "sdvosb", "vosb", "wosb", "edwosb", "native", "large"]


@cache
def industries() -> dict[str, str]:
    """Every NAICS code and its official name, at the 2, 4 and 6 digit levels."""
    return json.loads(resources.files("recompete").joinpath("industries.json").read_text("utf-8"))


def _unique(values: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for value in values:
        seen.setdefault(value.casefold(), value)
    return list(seen.values())


class Profile(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    keywords: list[Term] = []
    # Words contract records use for this work. They count only within the company's industries.
    record_words: list[Term] = []
    exclude: list[Term] = []
    # Contracts the company won or would bid on, and ones it wouldn't. AI reads them when it grades.
    wanted: list[Example] = Field(default=[], max_length=MOST_EXAMPLES)
    unwanted: list[Example] = Field(default=[], max_length=MOST_EXAMPLES)
    naics: list[str] = []
    # Certifications the company holds. Empty means not stated, so nothing is hidden.
    statuses: list[Status] = []
    states: list[Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]] = []
    min_value: float | None = None
    max_value: float | None = None

    @field_validator(
        "keywords", "record_words", "exclude", "naics", "statuses", "states", "wanted", "unwanted"
    )
    @classmethod
    def tidy(cls, values: list[str]) -> list[str]:
        if len(values) > 60:
            raise ValueError("Use 60 entries or fewer.")
        return _unique(values)

    @field_validator("naics")
    @classmethod
    def known_codes(cls, values: list[str]) -> list[str]:
        for code in values:
            if code not in industries():
                raise ValueError(f"{code} isn't a known industry code.")
        return values

    @field_validator("min_value", "max_value")
    @classmethod
    def positive(cls, value: float | None) -> float | None:
        if value is not None and not 0 <= value < 1e13:
            raise ValueError("Enter a contract value of zero or more.")
        return value

    @model_validator(mode="after")
    def consistent(self) -> Profile:
        if "large" in self.statuses and len(self.statuses) > 1:
            raise ValueError("A company can't be both large and certified small.")
        low, high = self.min_value, self.max_value
        if low is not None and high is not None and low > high:
            raise ValueError("The smallest contract value is above the largest.")
        return self


class Outdated(Exception):
    """The profile was saved somewhere else since this copy of it was read."""


def load(con: sqlite3.Connection) -> dict | None:
    row = con.execute("SELECT data, updated FROM profile WHERE id = 1").fetchone()
    if row is None:
        return None
    # Profiles saved by an earlier version lack these.
    newer: dict = {"record_words": [], "wanted": [], "unwanted": []}
    return newer | json.loads(row["data"]) | {"updated": row["updated"]}


def replace(con: sqlite3.Connection, profile: Profile, read: str | None) -> dict:
    """Save, unless the profile is no longer the one that was read. None means there was none."""
    with con:
        con.execute("BEGIN IMMEDIATE")
        if (load(con) or {}).get("updated") != read:
            raise Outdated
        return save(con, profile)


def save(con: sqlite3.Connection, profile: Profile) -> dict:
    updated = datetime.now(UTC).isoformat(timespec="microseconds")
    con.execute(
        "INSERT INTO profile (id, data, updated) VALUES (1, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET data = excluded.data, updated = excluded.updated",
        (profile.model_dump_json(), updated),
    )
    return profile.model_dump() | {"updated": updated}
