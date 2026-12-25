"""Finds the notice that looks like the replacement for an expiring contract.

There are two kinds of link:

  named   the notice gives the contract's number
  likely  the same office is buying the same type of work in the same words

Every link keeps its reasons, so a person can judge it. A likely link is a lead,
not a fact: the government publishes no list of which notice replaces what.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from recompete.matching.places import NAMES, named_countries, named_states
from recompete.store import db

NAMED, LIKELY = "named", "likely"
# Raise this when the rules change, so that links made by the old ones are made again.
RULES = 2

# How alike the wording has to be, from 0 to 1, before a link is worth showing.
ALIKE = 0.67
# Enough when the notice also names the company that holds the contract.
ALIKE_WITH_HOLDER = 0.4
# Alike enough to overlook a different place: the two records often list
# different ones, such as the office and the site.
SAME_WORDS = 0.9
MOST_PER_NOTICE = 3
# Another office of the same department has to use at least this many of the same words.
WORDS_ELSEWHERE = 3

NUMBER = re.compile(r"\b[A-Z0-9][A-Z0-9-]{8,24}\b")
# Office, fiscal year, type of document, serial number: 36C262 26 Q 0123.
OFFICE = re.compile(r"([A-Z0-9]{6})\d\d[A-Z][A-Z0-9]{4,}")
# Words found in every kind of contract, which say nothing about the work.
_COMMON = (
    "the of and for to in at on or by with from is this that will be are as service services "
    "support contract contracts award option year years base fy task order period performance "
    "exercise new follow followon recompete requirement requirements provide sources sought notice "
    "presolicitation solicitation synopsis combined intent amendment funding eo rfi rfp rfq "
    "contractor government idiq bpa call non"
)
COMMON = frozenset(_COMMON.split())
# Shared by everything bought for a site, so not a sign of the same work.
_SITES = (
    "river lake creek dam lock fort camp joint base afb naval navy army air force station center "
    "va vamc hospital clinic medical national park forest district region area office building "
    "plant ammunition arsenal depot school upgrade upgrades "
    "bldg north south east west northern southern eastern western new county city"
)
PART_NUMBER = re.compile(r"\b\d{4}-?\d{2}-?\d{3}-?\d{4}(?!\d)")
# "PMA-201", "PMS 470" and "Group 7" each name one of several.
LABEL = re.compile(
    r"\b(?!(?:FY|EO|CY|PY|TO|DO|AT|ON|OF|IN|FOR|THE|AND)\b)([A-Z]{2,4})[- ]?(?!20\d\d)(\d{2,4})\b"
    r"|\b(GROUP|LOT|BUILDING|BLDG|UNIT|AREA|REGION|DISTRICT|ZONE)[- ]?(\d{1,4})\b"
)
# Standing invitations that lead to many unrelated contracts.
UMBRELLA = re.compile(r"commercial solutions opening|broad agency announcement|\bBAA\b", re.I)
SHIP = re.compile(r"\b(?:USS|USNS|USCGC|CGC) ([A-Z]+)")
VESSEL = re.compile(r"\bY[A-Z]{1,2}-\d{2,4}\b")
COMPANY_ENDINGS = re.compile(
    r"[\s,.]+(?:INC|INCORPORATED|LLC|L\.L\.C|LLP|LP|L\.P|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|"
    r"THE|PLLC|PC|JV)\.?$"
)


@dataclass(slots=True)
class Link:
    notice_id: str
    contract_id: str
    kind: str
    score: float
    words: list[str] = field(default_factory=list)
    holder: bool = False
    office: bool = False
    place: str = ""
    apart: str = ""  # the two states, when the records give different ones

    @property
    def row(self) -> tuple:
        reasons = {
            "words": self.words,
            "holder": self.holder,
            "office": self.office,
            "place": self.place,
            "apart": self.apart,
        }
        return (self.notice_id, self.contract_id, self.kind, self.score, json.dumps(reasons))


def squash(number: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", number.upper())


def office_of(number: str) -> str:
    """The buying office's code, which starts every contract and solicitation number."""
    found = OFFICE.fullmatch(squash(number))
    return found[1] if found else ""


def stems(text: str) -> dict[str, str]:
    """The telling words in a text: a rough stem for comparing, and the word as written."""
    found: dict[str, str] = {}
    for word in re.findall(r"[a-z][a-z0-9]{2,}", text.lower()):
        if word in COMMON:
            continue
        stem = re.sub(r"ies$", "y", word)
        stem = re.sub(r"(?<=[a-z]{3})(?:ing|ed|es|s)$", "", stem)
        found.setdefault(stem, word)
    return found


SITES = frozenset(stems(f"{_SITES} {' '.join(NAMES)} washington columbia"))


def is_repeatable(psc: str) -> bool:
    """Whether work of this type tends to be bought again.

    Buildings and their design (Y, Z, C), repairs to one ship (J998, J999) and single
    voyages (V124) are projects. Codes starting with a number are goods.
    """
    projects = ("Y", "Z", "C", "J998", "J999", "V124")
    return not (psc.startswith(projects) or psc[:1].isdigit())


def same_work(a: sqlite3.Row, b: sqlite3.Row) -> bool:
    if a["psc"] and a["psc"] == b["psc"]:
        return True
    return bool(a["naics"]) and a["naics"][:5] == b["naics"][:5]


def department(agency: str) -> str:
    """One key for "DEPT OF DEFENSE" and "Department of Defense"."""
    words = re.findall(r"[a-z]+", agency.lower())
    return " ".join(sorted(set(words) - {"dept", "department", "of", "the", "and"}))


def same_part(title: str, description: str) -> bool:
    """False when the notice is about one numbered part and the contract isn't."""
    parts = {squash(n) for n in PART_NUMBER.findall(title)}
    return not parts or bool(parts & {squash(n) for n in PART_NUMBER.findall(description)})


def _labels(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = defaultdict(set)
    for name, number, place, which in LABEL.findall(text.upper()):
        found[name or place].add(number or which)
    return found


def same_labels(title: str, description: str) -> bool:
    """False when both use a label such as "Group" with different numbers.

    Also false when the contract is for one named ship and the title isn't.
    """
    ships = set(SHIP.findall(description.upper()))
    if ships and not any(ship in title.upper() for ship in ships):
        return False
    vessels, others = (set(VESSEL.findall(t.upper())) for t in (title, description))
    if vessels and others and not vessels & others:
        return False
    ours, theirs = _labels(title), _labels(description)
    return all(ours[name] & theirs[name] for name in ours.keys() & theirs.keys())


def same_country(title: str, description: str, title_states: set[str], contract_state: str) -> bool:
    """False when they name different countries, or one names a country and the other a state."""
    ours, theirs = named_countries(title), named_countries(description)
    if ours and theirs:
        return bool(ours & theirs)
    return not (ours and contract_state) and not (theirs and title_states)


def holder_name(company: str) -> str:
    """The company's name as a notice would write it, or nothing if it's too short to trust."""
    name = company.upper().strip(" .,")
    while (shorter := COMPANY_ENDINGS.sub("", name)) != name:
        name = shorter
    return name if len(name) >= 8 or (" " in name and len(name) >= 6) else ""


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _in_time(notice: sqlite3.Row, contract: sqlite3.Row) -> bool:
    """The contract was already running when the notice came out, and ends around then."""
    posted, start = _day(notice["posted"]), _day(contract["start_date"])
    end = _day(contract["end_date"])
    if not posted or not end:
        return False
    if start and start > posted - timedelta(days=30):
        return False
    ahead = 540 if notice["kind"] == "early" else 365
    return posted - timedelta(days=120) <= end <= posted + timedelta(days=ahead)


class Finder:
    def __init__(self, contracts: Iterable[sqlite3.Row]):
        everything = list(contracts)
        self.contracts = [r for r in everything if is_repeatable(r["psc"])]
        self.words = {r["id"]: stems(r["description"]) for r in self.contracts}
        self.by_number: dict[str, list[sqlite3.Row]] = defaultdict(list)
        self.by_office: dict[str, list[sqlite3.Row]] = defaultdict(list)
        # A notice can name any contract. Only the guesses are limited to repeatable work.
        for r in everything:
            self.by_number[squash(r["award_id"])].append(r)
        for r in self.contracts:
            if office := office_of(r["award_id"]):
                self.by_office[office].append(r)
        self.by_word: dict[tuple[str, str], list[sqlite3.Row]] = defaultdict(list)
        offices: dict[str, set[str]] = defaultdict(set)
        for r in self.contracts:
            key, office = department(r["agency"]), office_of(r["award_id"])
            for word in self.words[r["id"]]:
                self.by_word[key, word].append(r)
                offices[word].add(office)
        # Several offices use it, so it names a type of work and not one place.
        self.work_words = {w for w, seen in offices.items() if len(seen) >= 5} - SITES
        seen = Counter(w for words in self.words.values() for w in words)
        total = len(self.contracts) + 1
        # Rare words count for more than common ones.
        self.weight: defaultdict[str, float] = defaultdict(lambda: math.log(total) ** 2)
        self.weight.update({w: math.log(total / (1 + n)) ** 2 for w, n in seen.items()})

    def _alike(self, a: Iterable[str], b: Iterable[str]) -> float:
        a, b = set(a), set(b)
        shared = sum(self.weight[w] for w in a & b)
        if not shared:
            return 0.0
        return shared / math.sqrt(sum(self.weight[w] for w in a) * sum(self.weight[w] for w in b))

    def links(self, notice: sqlite3.Row) -> list[Link]:
        text = f"{notice['title']} {notice['description']}".upper()
        named = self._named(notice, text)
        if named or notice["kind"] not in ("open", "early"):
            return named
        return self._likely(notice, text)

    def _named(self, notice: sqlite3.Row, text: str) -> list[Link]:
        numbers = {squash(n) for n in NUMBER.findall(text) if re.search(r"\d", n)}
        numbers.discard(squash(notice["solicitation"]))
        links = []
        for number in numbers:
            # Orders under different agreements can share a number. Skip those.
            found = self.by_number.get(number, []) if len(number) >= 9 else []
            if len(found) == 1:
                start, posted = _day(found[0]["start_date"]), _day(notice["posted"])
                # A contract that has only just started is what the notice led to.
                just_begun = timedelta(days=30 if notice["kind"] in ("open", "early") else 0)
                if start and posted and start < posted - just_begun:
                    links.append(Link(notice["id"], found[0]["id"], NAMED, 1.0))
        return sorted(links, key=lambda link: link.contract_id)[:10]

    def _likely(self, notice: sqlite3.Row, text: str) -> list[Link]:
        if not is_repeatable(notice["psc"]) or UMBRELLA.search(notice["title"]):
            return []
        title = stems(notice["title"])
        written = named_states(notice["title"])
        places = written or ({notice["state"]} if notice["state"] else set())
        links = []
        office = office_of(notice["solicitation"])
        near = self.by_office.get(office, []) if office else []
        for contract in [*near, *self._elsewhere(notice, title, office)]:
            if not same_work(notice, contract) or not _in_time(notice, contract):
                continue
            words = self.words[contract["id"]]
            alike = self._alike(title, words)
            if alike < ALIKE_WITH_HOLDER:
                continue
            asked, bought = notice["title"], contract["description"]
            if not same_part(asked, bought) or not same_labels(asked, bought):
                continue
            shared = sorted(title.keys() & words.keys(), key=lambda w: (-self.weight[w], w))
            if self.work_words.isdisjoint(shared):
                continue
            same_office = office and office == office_of(contract["award_id"])
            state = contract["state"]
            if (
                places
                and state
                and state not in places
                and (written or not same_office or alike < SAME_WORDS)
            ):
                continue
            if not same_country(asked, bought, written, state):
                continue
            name = holder_name(contract["incumbent"])
            holder = bool(name) and re.search(rf"\b{re.escape(name)}\b", text) is not None
            if not same_office and (alike < SAME_WORDS or len(shared) < WORDS_ELSEWHERE):
                continue
            if alike < ALIKE and not holder:
                continue
            links.append(
                Link(
                    notice["id"],
                    contract["id"],
                    LIKELY,
                    round(alike + holder, 3),
                    [title[w] for w in shared[:6]],
                    holder,
                    bool(same_office),
                    state if state in places else "",
                    f"{min(places)} and {state}"
                    if places and state and state not in places
                    else "",
                )
            )
        links.sort(key=lambda link: (-link.score, link.contract_id))
        # Only near ties with the best one are worth a second look.
        return [x for x in links if x.score >= links[0].score - 0.15][:MOST_PER_NOTICE]

    def _elsewhere(
        self, notice: sqlite3.Row, title: dict[str, str], office: str
    ) -> list[sqlite3.Row]:
        """Contracts of the same department's other offices that share the rarest word."""
        if len(title) < WORDS_ELSEWHERE:
            return []
        rarest = max(title, key=lambda w: (self.weight[w], w))
        found = self.by_word.get((department(notice["agency"]), rarest), [])
        return [r for r in found if not office or office_of(r["award_id"]) != office]


def refresh(con: sqlite3.Connection) -> int:
    """Look for links again. Run after new notices or contracts arrive."""
    finder = Finder(
        con.execute(
            "SELECT id, award_id, incumbent, agency, naics, psc, state, start_date, end_date, "
            "description FROM contracts"
        )
    )
    found = [
        link
        for notice in con.execute(
            "SELECT id, title, description, kind, solicitation, agency, naics, psc, state, posted "
            "FROM notices WHERE active = 1 AND latest = 1 AND kind != 'award'"
        )
        for link in finder.links(notice)
    ]
    with con:
        con.execute("DELETE FROM links")
        con.executemany("INSERT INTO links VALUES (?, ?, ?, ?, ?)", (link.row for link in found))
        con.execute(f"PRAGMA user_version = {RULES}")
    return len(found)


def fill(path: Path | str) -> None:
    """Make the links again if an earlier version made them, or never did."""
    con = db.connect(path)
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] != RULES:
            refresh(con)
    finally:
        con.close()
