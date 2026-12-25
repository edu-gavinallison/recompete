"""Finds where the work is, for notices that leave the place blank. Most do."""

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

# After words like these, the text says where the work is.
_CUE = re.compile(
    r"(?:places?|locations?) of (?:contract )?(?:performance|work|service)"
    r"|(?:performance|project|work|service|job) (?:location|site)s?\b",
    re.IGNORECASE,
)
_FACILITY = re.compile(r"\b([A-Z]{2})\d{3}\b")  # Army Reserve sites, such as MO015
_ZIP = re.compile(r"\b([A-Z]{2})[ .,]+\d{5}\b")
_CITY = re.compile(r"\b[A-Z][a-z]+\.?, ([A-Z]{2})\b")

ABROAD = "abroad"
# Left out: Georgia, Jordan, Chad and others that are also states, people or food.
_COUNTRY = re.compile(
    r"\b(?:Afghanistan|Australia|Austria|Bahrain|Belgium|Brazil|Bulgaria|Cambodia|Canada|Colombia|"
    r"Croatia|Cuba|Cyprus|Denmark|Diego Garcia|Djibouti|Egypt|Estonia|Ethiopia|Finland|France|"
    r"Germany|Ghana|Greece|Greenland|Guatemala|Haiti|Honduras|Hungary|Iceland|India|Indonesia|"
    r"Iraq|Israel|Italy|Japan|Kazakhstan|Kenya|Kosovo|Kuwait|Latvia|Lithuania|Malaysia|Mongolia|"
    r"Morocco|Nepal|Netherlands|Nigeria|Norway|Okinawa|Oman|Pakistan|Panama|Paraguay|Philippines|"
    r"Poland|Portugal|Qatar|Romania|Saudi(?: Arabia)?|Senegal|Singapore|Slovakia|South Korea|Spain|"
    r"Sweden|Switzerland|Tanzania|Thailand|Tunisia|Uganda|Ukraine|United Arab Emirates|"
    r"United Kingdom|Uzbekistan|Vietnam|Zambia)\b(?! City)",
    re.IGNORECASE,
)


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


def named_countries(text: str) -> set[str]:
    return {name.lower().removesuffix(" arabia") for name in _COUNTRY.findall(text)}


def _abroad(text: str) -> set[str]:
    return {ABROAD} if named_countries(text) else set()


def stated_places(title: str, description: str) -> set[str]:
    """States the notice gives as the place of work, and ABROAD for another country.

    Where agencies also filled in the place, these agree about 97% of the time.
    """
    found = named_states(title) | {c for c in _FACILITY.findall(title) if c in CODES}
    found |= _abroad(title)
    for cue in _CUE.finditer(description):
        after = description[cue.end() : cue.end() + 160]
        found |= named_states(after) | {c for c in _ZIP.findall(after) if c in CODES}
        found |= _abroad(after)
    return found


def mentioned_states(description: str) -> set[str]:
    """Every state in the text. Some are only addresses, so this is weaker evidence."""
    codes = {*_CITY.findall(description), *_ZIP.findall(description)} & CODES
    return codes | {NAMES[name.lower()] for name in _NAME.findall(description)}
