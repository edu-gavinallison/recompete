"""Decides which notices and contracts fit a profile, and says why.

These rules use no AI. If you have AI grade contracts, its grade replaces the level (see grades.py).

There is no hidden formula. A record fits because its title uses your words,
its industry code is yours, or both:

  3  strong    your words in the title, and your industry
  2  good      your words in the title, or your industry plus your words in the text
  1  possible  your industry only, or several of your words in the text when the
               record names no industry

A few kinds of work go by several names, such as janitorial and custodial. Your
words cover the others too (see synonyms.py).

Words taken from contract records count only in the title, and only when the
industry is yours. The same words often mean something else in other industries.

Anything you could not bid on is left out first.

When you choose states, a notice whose place is blank is judged by its text. If
the text puts the work elsewhere, it's left out. If it only mentions other
states, it's possible at most, and if it gives no place at all, good at most.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from recompete.matching import grades
from recompete.matching.places import mentioned_states, stated_places
from recompete.matching.profile import Profile, _unique, load
from recompete.matching.synonyms import others
from recompete.store.db import now
from recompete.store.queries import phrase

STRONG, GOOD, POSSIBLE = 3, 2, 1

# Who may bid on each set-aside. Codes that aren't listed are open to everyone.
SET_ASIDES = {
    "SBA": {"small"},
    "8A": {"8a"},
    "8AN": {"8a"},
    "HZC": {"hubzone"},
    "HZS": {"hubzone"},
    "SDVOSBC": {"sdvosb"},
    "SDVOSBS": {"sdvosb"},
    "VSA": {"vosb", "sdvosb"},
    "VSS": {"vosb", "sdvosb"},
    "WOSB": {"wosb", "edwosb"},
    "WOSBSS": {"wosb", "edwosb"},
    "EDWOSB": {"edwosb"},
    "EDWOSBSS": {"edwosb"},
    "ISBEE": {"native"},
    "IEE": {"native"},
    "BICiv": {"native"},
}


def may_bid(set_aside: str, statuses: Sequence[str]) -> bool:
    allowed = SET_ASIDES.get(set_aside)
    if not statuses or allowed is None:
        return True
    held = set(statuses)
    if "large" not in held:
        held.add("small")  # every certification here is for small businesses
    return bool(held & allowed)


@dataclass(slots=True)
class Match:
    record_id: str
    level: int
    title: list[str] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    industry: str = ""
    place: str = ""  # unknown, or the other states its text mentions
    grade: int | None = None  # from AI, when it has graded the contract

    @property
    def row(self) -> tuple:
        reasons = {"title": self.title, "text": self.text, "industry": self.industry}
        if self.place:
            reasons["place"] = self.place
        return (self.record_id, self.level, len(self.title), json.dumps(reasons), self.grade)


def wording(term: str) -> re.Pattern:
    """The term as written, allowing for plurals.

    The search index also joins "managed" with "management", which is right for
    a search box and wrong for a match. Short capitals such as IT keep their
    case, so "IT support" doesn't match "to make it support".
    """
    words = []
    for word in re.findall(r"\w+", term):
        if len(word) <= 3 and word.isupper():
            words.append(re.escape(word))
        elif len(word) > 3 and word.lower().endswith(("ies", "y")):
            stem = word[:-3] if word.lower().endswith("ies") else word[:-1]
            words.append(f"(?i:{re.escape(stem)}(?:y|ies))")
        else:
            stem = word[:-1] if len(word) > 3 and re.search(r"[^s]s$", word, re.I) else word
            words.append(f"(?i:{re.escape(stem)}(?:s|es)?)")
    return re.compile(r"\b" + r"[\W_]+".join(words) + r"\b")


def _hits(con, table: str, columns: str, terms: list[str]) -> dict[int, list[str]]:
    """Which terms appear in the given columns of which rows."""
    found: dict[int, list[str]] = defaultdict(list)
    text = " || ' | ' || ".join(columns.split())
    for term in terms:
        words = phrase(term)
        if not words:
            continue
        exact = wording(term)
        for rowid, value in con.execute(
            f"SELECT rowid, {text} FROM {table} WHERE {table} MATCH ?",
            (f"{{{columns}}} : {words}",),
        ):
            if exact.search(value):
                found[rowid].append(term)
    return found


def _ours(code: str, wanted: tuple[str, ...]) -> bool:
    return bool(wanted) and code.startswith(wanted)


def _level(title: list[str], text: list[str], code: str, wanted: tuple[str, ...]) -> int:
    ours = _ours(code, wanted)
    if title and ours:
        return STRONG
    if title or (ours and text):
        return GOOD
    if ours:
        return POSSIBLE
    # Standard clauses mention things like cybersecurity in notices for pumps and
    # bearings, so words in the text don't count against a different industry.
    other = bool(wanted and code)
    return POSSIBLE if len(text) > 1 and not other else 0


def _place(r: sqlite3.Row, states: list[str]) -> tuple[int, str]:
    """The best level a notice can have given where the work is, and a note about it."""
    if r["country"] not in ("", "USA"):
        return 0, ""
    if r["state"]:
        return (STRONG if r["state"] in states else 0), ""
    stated = stated_places(r["title"], r["description"])
    if stated:
        return (0 if stated.isdisjoint(states) else STRONG), ""
    mentioned = mentioned_states(r["description"])
    if not mentioned:
        return GOOD, "unknown"
    if mentioned.isdisjoint(states):
        return POSSIBLE, ", ".join(sorted(mentioned)[:4])
    return STRONG, ""


def _found(con, table: str, columns: str, terms: list[str]) -> dict[int, list[str]]:
    """Like _hits, but also finds the same work in other words. Gives the words the record uses."""
    found = _hits(con, table, columns, terms)
    exact = {rowid: set(hits) for rowid, hits in found.items()}
    for term in terms:
        swapped: set[int] = set()
        for rowid, hits in _hits(con, table, columns, others(term)).items():
            # One keyword counts once, however many ways the record says it.
            if term not in exact.get(rowid, ()) and rowid not in swapped:
                swapped.add(rowid)
                if hits[0].lower() not in (h.lower() for h in found[rowid]):
                    found[rowid].append(hits[0])
    return found


# A notice you can still answer.
LIVE = (
    "((kind = 'open' AND deadline_utc >= :now) OR "
    "(kind = 'early' AND (deadline_utc = '' OR deadline_utc >= :now)))"
)


def match_notices(con: sqlite3.Connection, p: Profile, live_only: bool = False) -> list[Match]:
    """Closed and awarded notices are matched too, so that every stage can show what fits."""
    title = _found(con, "notices_fts", "title", p.keywords)
    text = _found(con, "notices_fts", "description", p.keywords)
    record = _hits(con, "notices_fts", "title", p.record_words)
    excluded = _hits(con, "notices_fts", "title", p.exclude)
    wanted = tuple(p.naics)
    matches = []
    for r in con.execute(
        "SELECT rowid, id, title, description, naics, set_aside_code, state, country FROM notices "
        f"WHERE active = 1 AND latest = 1{f' AND {LIVE}' if live_only else ''}",
        {"now": now()},
    ):
        if r["rowid"] in excluded or not may_bid(r["set_aside_code"], p.statuses):
            continue
        in_title = title.get(r["rowid"], [])
        if r["rowid"] in record and _ours(r["naics"], wanted):
            in_title = _unique([*in_title, *record[r["rowid"]]])
        in_text = [t for t in text.get(r["rowid"], []) if t not in in_title]
        if level := _level(in_title, in_text, r["naics"], wanted):
            ours = r["naics"] if wanted and r["naics"].startswith(wanted) else ""
            most, place = _place(r, p.states) if p.states else (STRONG, "")
            if most:
                matches.append(Match(r["id"], min(level, most), in_title, in_text, ours, place))
    return matches


def match_contracts(con: sqlite3.Connection, p: Profile) -> list[Match]:
    # Contracts have no title. Their short description does that job.
    title = _found(con, "contracts_fts", "description", p.keywords)
    # Exact words only: "Landscaping Services" is the name of a whole industry.
    text = _hits(con, "contracts_fts", "psc_label naics_label", p.keywords)
    record = _hits(con, "contracts_fts", "description", p.record_words)
    excluded = _hits(con, "contracts_fts", "description", p.exclude)
    wanted = tuple(p.naics)
    matches = []
    for r in con.execute("SELECT rowid, id, naics, state, amount FROM contracts"):
        if r["rowid"] in excluded:
            continue
        # Contracts without a state are nearly all for work overseas.
        if p.states and r["state"] not in p.states:
            continue
        if r["amount"] is not None:
            if p.min_value is not None and r["amount"] < p.min_value:
                continue
            if p.max_value is not None and r["amount"] > p.max_value:
                continue
        in_title = title.get(r["rowid"], [])
        if r["rowid"] in record and _ours(r["naics"], wanted):
            in_title = _unique([*in_title, *record[r["rowid"]]])
        in_text = [t for t in text.get(r["rowid"], []) if t not in in_title]
        if level := _level(in_title, in_text, r["naics"], wanted):
            ours = r["naics"] if wanted and r["naics"].startswith(wanted) else ""
            matches.append(Match(r["id"], level, in_title, in_text, ours))
    return matches


def refresh(con: sqlite3.Connection) -> int:
    """Score everything again. Run after the profile or the data changes."""
    while True:
        saved = load(con)
        matches: list[Match] = []
        if saved:
            profile = Profile.model_validate(saved)
            contracts = grades.apply(con, profile, match_contracts(con, profile))
            matches = match_notices(con, profile) + contracts
        with con:
            con.execute("BEGIN IMMEDIATE")  # nobody can save a profile from here on
            if load(con) != saved:
                continue  # it was saved while this was matching to the old one
            con.execute("DELETE FROM matches")
            con.executemany(
                "INSERT INTO matches (record_id, level, hits, reasons, grade) "
                "VALUES (?, ?, ?, ?, ?)",
                (m.row for m in matches),
            )
        return len(matches)


def _uses(keyword: str, words: Counter[str]) -> int:
    return sum(words[t] for t in {t.lower() for t in [keyword, *others(keyword)]})


def preview(con: sqlite3.Connection, p: Profile) -> dict:
    """Counts for a profile that hasn't been saved, plus codes and words worth a look."""
    notices = match_notices(con, p, live_only=True)
    contracts = grades.apply(con, p, match_contracts(con, p))
    running = {
        id for (id,) in con.execute("SELECT id FROM contracts WHERE end_date >= date('now')")
    }

    def levels(matches: list[Match]) -> dict:
        counted = Counter(m.level for m in matches)
        return {"strong": counted[STRONG], "good": counted[GOOD], "possible": counted[POSSIBLE]}

    ahead = [m for m in contracts if m.record_id in running]
    words: Counter[str] = Counter()
    for m in [*notices, *ahead]:
        words.update(t.lower() for t in m.title)
    return {
        "notices": levels(notices),
        "contracts": levels(ahead),
        "keywords": {k: _uses(k, words) for k in p.keywords},
        "record_words": {w: words[w.lower()] for w in p.record_words},
        "suggested_naics": _suggest_codes(con, p, notices, contracts),
    }


def _suggest_codes(con, p: Profile, notices: list[Match], contracts: list[Match]) -> list[str]:
    """Industry codes that often come with these keywords but aren't in the profile.

    Each keyword counts once, split by how its records are coded. That way a broad phrase such as
    "project management", which turns up under every code, can't decide the answer.
    """
    counted: dict[str, Counter[str]] = defaultdict(Counter)
    for table, matches in (("notices", notices), ("contracts", contracts)):
        found = {m.record_id: m.title for m in matches if m.title and not m.industry}
        ids = list(found)
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            for record_id, code in con.execute(
                f"SELECT id, naics FROM {table} WHERE id IN ({', '.join('?' * len(chunk))}) "
                "AND length(naics) = 6",
                chunk,
            ):
                for keyword in found[record_id]:
                    counted[keyword][code] += 1
    score: defaultdict[str, float] = defaultdict(float)
    clear = set()
    for codes in counted.values():
        total = codes.total()
        for code, n in codes.items():
            score[code] += n / total
            if n >= 3 and n / total >= 0.3:
                clear.add(code)
    return [code for code in sorted(score, key=lambda c: -score[c]) if code in clear][:4]
