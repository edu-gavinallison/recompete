"""Suggests phrases and industry codes from the contracts a company already holds.

A company's website and the government often use different words for the same work, so a
company's own contracts are a better source of phrases. A phrase is worth suggesting when it
turns up in the company's contracts far more than in everyone else's.

Nothing is added without the user choosing it.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Sequence

from recompete.matching import grades
from recompete.matching.rules import wording
from recompete.store.queries import phrase

MOST_PHRASES = 20
MOST_CODES = 6
LONGEST = 3  # words in a phrase
COMMON = 600  # contracts. A phrase in this many says little about one company.
USED_ELSEWHERE = 4  # other contracts a phrase has to appear in
SAME_WORK = 3  # times likelier than usual that those are in the company's own industries
ENOUGH = 50  # times likelier than usual to be this company's, after which more doesn't count
MOST_EXAMPLES = 20
REPEAT = 0.5  # share of words two descriptions have in common before one repeats the other
SEEN = 0.4  # what a contract is still worth once a phrase explains it


def _words(text: str) -> set[str]:
    return set(text.split())


_ENDINGS = _words(
    "llc inc incorporated corp corporation co company ltd limited lp llp pllc pc plc the"
)
# Words that can sit inside a phrase but can't start or end one.
_JOINING = _words(
    "a an and are as at be by for from in into is it its of on or per that the their this to under "
    "with within was will shall which who"
)
# Words about the paperwork rather than the work. A phrase made only of these says nothing.
_PAPERWORK = _words(
    "action additional agency agreement amendment annual award awarded base bpa call contract "
    "contracted contracting contractor contracts department exercise federal fiscal follow fund "
    "funding funds government gsa idiq igf incremental line modification month monthly mod new no "
    "number office option order ordering orders ot period performance pop project provide provided "
    "provides providing purchase purpose request required requirement requirements schedule scope "
    "service services statement support supports task tasks title total type us usa va various "
    "work year years"
)


def plain(name: str) -> str:
    """A company's name without punctuation, capitals or endings such as LLC."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("'", "").replace(".", ""))
    while words and words[-1] in _ENDINGS:
        words.pop()
    if words and words[0] == "the":
        words.pop(0)
    return " ".join(words)


def holders(con: sqlite3.Connection, name: str) -> list[dict]:
    """Companies in the contract records that could be this one, the closest name first."""
    wanted = plain(name)
    if len(wanted) < 3:
        return []
    found = []
    for holder, count in con.execute(
        "SELECT incumbent, count(*) FROM contracts WHERE incumbent <> '' GROUP BY incumbent"
    ):
        known = plain(holder)
        if known == wanted or known.startswith(wanted + " "):
            found.append((known != wanted, -count, holder))
    return [{"name": holder, "contracts": -count} for _, count, holder in sorted(found)[:8]]


def _phrases(description: str, own_name: set[str]) -> set[str]:
    """Every run of one to three words that could name a kind of work."""
    found = set()
    for part in re.split(r"[^\w\s'/&-]+", description.lower()):
        words = re.findall(r"[a-z0-9]+", part.replace("'", ""))
        for size in range(1, LONGEST + 1):
            for start in range(len(words) - size + 1):
                run = words[start : start + size]
                if run[0] in _JOINING or run[-1] in _JOINING:
                    continue
                if any(re.search(r"\d", w) or w in own_name for w in run):
                    continue
                if all(w in _PAPERWORK or w in _JOINING or len(w) < 3 for w in run):
                    continue
                if size == 1 and len(run[0]) < 5:
                    continue  # short single words are mostly abbreviations with several meanings
                found.add(" ".join(run))
    return found


def _examples(rows: list[sqlite3.Row]) -> list[str]:
    """What the newest contracts are for, without the ones that repeat another."""
    seen: list[set[str]] = []
    found = []
    for r in sorted(rows, key=lambda r: (r["start_date"], r["id"]), reverse=True):
        words = set(re.findall(r"[a-z0-9]{3,}", r["description"].lower()))
        if words and not any(len(words & s) / len(words | s) >= REPEAT for s in seen):
            seen.append(words)
            found.append(grades.work(r)[1])
    return found[:MOST_EXAMPLES]


def suggest(con: sqlite3.Connection, names: Sequence[str], known: Sequence[str] = ()) -> dict:
    """Phrases and codes from the contracts these companies hold, the most telling first."""
    marks = ", ".join("?" * len(names))
    rows = con.execute(
        "SELECT id, description, naics, naics_label, psc_label, start_date FROM contracts "
        f"WHERE incumbent IN ({marks})",
        list(names),
    ).fetchall()
    if not rows:
        return {"contracts": 0, "phrases": [], "naics": [], "examples": []}

    own_name = {w for n in names for w in plain(n).split() if w not in _PAPERWORK}
    using: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for run in _phrases(row["description"], own_name):
            using[run].add(row["id"])

    # Similar work is often filed under a neighbouring code, so compare the first four digits.
    fields = {r["naics"][:4] for r in rows if len(r["naics"]) >= 4}
    own = {r["id"] for r in rows}
    industries = [
        n
        for (code, n) in con.execute(
            "SELECT substr(naics, 1, 4), count(*) FROM contracts GROUP BY 1"
        )
        if code in fields
    ]
    (everyone,) = con.execute("SELECT count(*) FROM contracts").fetchone()
    usual = sum(industries) / everyone
    already = [wording(k) for k in known]
    scored = {}
    # The phrases the company uses most. The rest would only be counted to be dropped.
    for run in sorted(using, key=lambda r: (-len(using[r]), -len(r), r))[:600]:
        if any(k.search(run) for k in already):
            continue
        others = [
            r["naics"][:4] in fields
            for r in con.execute(
                "SELECT id, naics FROM contracts WHERE rowid IN "
                "(SELECT rowid FROM contracts_fts WHERE contracts_fts MATCH ?) LIMIT ?",
                (f"description : {phrase(run)}", COMMON + 1),
            )
            if r["id"] not in own
        ]
        # A phrase nobody else uses can't find other work, and one everybody uses finds any work.
        if not USED_ELSEWHERE <= len(others) < COMMON:
            continue
        # Words for a kind of work turn up in one line of business. Places and filler don't.
        same = sum(others) / len(others)
        if same < min(usual * SAME_WORK, 0.5):
            continue
        mine, total = len(using[run]), len(others) + len(using[run])
        more = min((mine / len(rows)) / (total / everyone), ENOUGH)
        if more > 1:
            scored[run] = (math.log(more) * same, total)

    # Take the phrase that explains the most contracts. One that is already explained counts
    # for less, so the list covers all of the company's work and not one job many times.
    worth = {r["id"]: 1.0 for r in rows}
    chosen: list[dict] = []
    while scored and len(chosen) < MOST_PHRASES:
        run = max(
            scored, key=lambda r: (sum(worth[i] for i in using[r]) * scored[r][0], scored[r][1], r)
        )
        chosen.append({"phrase": run, "yours": len(using[run]), "all": scored.pop(run)[1]})
        for i in using[run]:
            worth[i] *= SEEN
        # A longer phrase finds nothing that the shorter one inside it doesn't.
        scored = {r: s for r, s in scored.items() if f" {run} " not in f" {r} "}

    codes = Counter(r["naics"] for r in rows if len(r["naics"]) == 6)
    return {
        "contracts": len(rows),
        "phrases": chosen,
        "naics": [{"code": code, "yours": n} for code, n in codes.most_common(MOST_CODES)],
        "examples": _examples(rows),
    }
