"""Picks real contracts to ask about, so the answers fill in what a website leaves out.

"What else do you do?" gets the same answer as the website. "Would you bid on this?" doesn't.
Most of the contracts asked about fit on industry alone, one from each of the largest kinds of
work. The rest are in industries the profile lacks, but where companies that do its work also
hold contracts. A yes to one of those shows an industry to add.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Sequence

from recompete.matching import grades
from recompete.matching.held import _JOINING, _PAPERWORK
from recompete.matching.profile import Profile, industries
from recompete.matching.rules import GOOD, POSSIBLE, match_contracts

INSIDE, OUTSIDE = 5, 3
CLEAR = 4  # words about the work a description needs before anyone can judge it
PEERS = 3  # companies in the same work that must hold contracts in an industry
UNSURE = range(35, 66)  # grades that say neither yes nor no


def _words(description: str) -> set[str]:
    found = re.findall(r"[a-z]{4,}", description.lower())
    return {w for w in found if w not in _PAPERWORK and w not in _JOINING}


def _typical(rows: list[sqlite3.Row], usual: Counter[str], total: int) -> sqlite3.Row | None:
    """The contract that best shows its kind of work: its words are common here, rare elsewhere."""
    words = {r["id"]: _words(r["description"][: grades.MOST_TEXT]) for r in rows}
    using = Counter(w for found in words.values() for w in found)
    telling = {
        w: math.sqrt(n / len(rows)) * math.log((n / len(rows)) / (usual[w] / total))
        for w, n in using.items()
        if n > 1 or len(rows) == 1
    }

    def shows(r: sqlite3.Row) -> float:
        # The word count is held down to a few, so a long list of duties doesn't win on length.
        best = sorted((telling.get(w, 0.0) for w in words[r["id"]]), reverse=True)[:CLEAR]
        return sum(best) - len(r["description"]) / 1_000

    clear = [r for r in rows if len(words[r["id"]]) >= CLEAR]
    return max(clear, key=lambda r: (shows(r), r["id"])) if clear else None


def _other_industries(rows: list[sqlite3.Row], found: dict[str, int]) -> list[str]:
    """Industries where companies that do this work are found more than companies in general."""
    holders: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        if r["incumbent"]:
            holders[r["naics"]].add(r["incumbent"])
    good = Counter(r["incumbent"] for r in rows if found.get(r["id"], 0) >= GOOD)
    peers = {name for name, n in good.items() if name and n > 1}
    everyone = {name for names in holders.values() for name in names}
    if not peers:
        return []
    usual = len(peers) / len(everyone)
    worth = {
        code: len(names & peers) * (len(names & peers) / len(names) / usual)
        for code, names in holders.items()
        if len(names & peers) >= PEERS and len(names & peers) / len(names) > usual
    }
    return sorted(worth, key=lambda c: (-worth[c], c))


def questions(con: sqlite3.Connection, p: Profile, asked: Sequence[str] = ()) -> list[dict]:
    """Contracts to ask about. Kinds of work that were asked about before aren't asked again."""
    matches = grades.apply(con, p, match_contracts(con, p))
    found = {m.record_id: m.level for m in matches}
    unsure = {
        m.record_id
        for m in matches
        if (m.level == POSSIBLE if m.grade is None else m.grade in UNSURE)
    }
    rows = con.execute(
        "SELECT id, incumbent, description, agency, naics, naics_label, psc_label FROM contracts "
        "WHERE end_date >= date('now')"
    ).fetchall()
    before = [*p.wanted, *p.unwanted, *asked]

    kinds: dict[str, list[sqlite3.Row]] = defaultdict(list)
    beyond: dict[str, list[sqlite3.Row]] = defaultdict(list)
    ours = tuple(p.naics)
    for r in rows:
        if r["id"] in unsure and not any(f"category: {r['psc_label']} |" in b for b in before):
            kinds[r["psc_label"]].append(r)
        elif (
            r["id"] not in found
            and r["naics"] in industries()
            and not (ours and r["naics"].startswith(ours))
            and not any(b.endswith(f"industry: {r['naics_label']}") for b in before)
        ):
            beyond[r["naics"]].append(r)

    usual = Counter(w for r in rows for w in _words(r["description"][: grades.MOST_TEXT]))
    picked: list[sqlite3.Row] = []

    def pick(groups: list[list[sqlite3.Row]], most: int) -> None:
        room = len(picked) + most
        for group in groups:
            if len(picked) < room and (one := _typical(group, usual, len(rows))):
                picked.append(one)

    pick(sorted(kinds.values(), key=lambda g: (-len(g), g[0]["psc_label"])), INSIDE)
    pick([beyond[c] for c in _other_industries(rows, found) if c in beyond], OUTSIDE)
    return [
        {
            "id": r["id"],
            "work": grades.work(r)[1],
            "description": " ".join(r["description"].split())[: grades.MOST_TEXT],
            "agency": r["agency"],
            "naics": r["naics"],
            "industry": r["naics_label"],
            "outside": r["id"] not in found,
        }
        for r in picked
    ]
