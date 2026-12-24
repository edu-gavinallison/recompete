"""Finds the US states a title names, for notices that leave the place of work blank."""

from __future__ import annotations

import re

NAMES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA",
    "michigan": "MI", "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT",
    "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ",
    "new mexico": "NM", "new york": "NY", "north carolina": "NC", "north dakota": "ND",
    "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR", "guam": "GU",
}  # fmt: skip
CODES = {*NAMES.values(), "WA", "DC"}
# Codes that are also words or common abbreviations. These need a comma before them.
UNCLEAR = {"AL", "CO", "HI", "ID", "IN", "LA", "MA", "ME", "MS", "OK", "OR", "PA", "PR", "VA"}

# "Virginia class" and "USS Ohio" are ships, the "Ohio River" runs through six states, and most of
# Kansas City is in Missouri.
_NAMES = "|".join(sorted(NAMES, key=len, reverse=True))
_NAME = re.compile(
    rf"(?<!uss )\b({_NAMES})\b(?! (?:class|river)\b|(?<=kansas) city\b)", re.IGNORECASE
)
_AFTER_COMMA = re.compile(r", ([A-Z]{2})\b")
_AFTER_IN = re.compile(r"\bin (?:[A-Z][a-z]+ )?([A-Z]{2})\b")  # "in NH", "in Northern MA"
_AT_END = re.compile(r"\s([A-Z]{2})[.)]?\s*$")


def named_states(title: str) -> set[str]:
    found = {NAMES[name.lower()] for name in _NAME.findall(title)}
    # In a title that is all capitals, ", OR" and ", CO" are usually not places.
    words = UNCLEAR if title.isupper() else set()
    found |= {code for code in _AFTER_COMMA.findall(title) if code in CODES - words}
    found |= {
        code
        for code in _AFTER_IN.findall(title)
        if code in CODES - {"VA", "ID", "PR", "OR", "IN", "ME", "HI"}
    }
    found |= {code for code in _AT_END.findall(title) if code in CODES - UNCLEAR}
    return found
