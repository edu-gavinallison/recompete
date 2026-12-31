"""Lists the words in a company's industries that its phrases don't cover.

Most contracts in an industry match on the industry alone. This gathers the words those contracts
use, so that a person or a model can pick the ones that mean the company's work. It is much
shorter to read than the contracts are.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict

from recompete.matching.held import _JOINING, _PAPERWORK, _phrases
from recompete.matching.profile import Profile
from recompete.matching.rules import POSSIBLE, match_contracts

MOST = 5000
COMMON = 900  # contracts. A word in this many finds too much.
HOLDERS = 2  # companies that have to use a word before it counts as the government's
LIKELIER = 1.5  # times more common in these contracts than in all of them
ENOUGH = 0.3  # or this share of its uses are in these contracts
SAME = 1.25  # a longer phrase is dropped when a word inside it finds about as many
EXAMPLE = 25  # characters either side of an abbreviation


def _runs(description: str) -> set[str]:
    """Phrases, plus the abbreviations that phrases leave out. A reader can tell what they mean."""
    short = set(re.findall(r"\b[a-z]{3,4}\b", description.lower())) - _JOINING - _PAPERWORK
    return _phrases(description, set()) | short


def _example(word: str, description: str) -> str:
    """Where an abbreviation is used, since the letters alone don't say much."""
    found = re.search(rf"\b{re.escape(word)}\b", description, re.IGNORECASE)
    if not found:
        return ""
    return " ".join(description[max(0, found.start() - EXAMPLE) : found.end() + EXAMPLE].split())


def unused(con: sqlite3.Connection, p: Profile) -> list[dict]:
    """Words from contracts that fit on industry alone, the most telling first."""
    possible = {m.record_id for m in match_contracts(con, p) if m.level == POSSIBLE}
    if not possible:
        return []
    here: Counter[str] = Counter()
    everywhere: Counter[str] = Counter()
    holders: dict[str, set[str]] = defaultdict(set)
    seen: dict[str, str] = {}
    total = 0
    for r in con.execute("SELECT id, incumbent, description FROM contracts"):
        total += 1
        runs = _runs(r["description"])
        everywhere.update(runs)
        if r["id"] in possible:
            here.update(runs)
            for run in runs:
                if len(holders[run]) < HOLDERS:
                    holders[run].add(r["incumbent"])
                seen.setdefault(run, r["description"])

    least = min(LIKELIER * len(possible) / total, ENOUGH)
    telling = [
        run
        for run, n in here.items()
        if len(holders[run]) >= HOLDERS
        and everywhere[run] <= COMMON
        and n / everywhere[run] >= least
    ]
    kept: set[str] = set()
    for run in sorted(telling, key=lambda r: (r.count(" "), r)):
        words = run.split()
        inside = (
            " ".join(words[i:j])
            for i in range(len(words))
            for j in range(i + 1, len(words) + 1)
            if j - i < len(words)
        )
        if not any(part in kept and here[part] <= SAME * here[run] for part in inside):
            kept.add(run)
    best = sorted(kept, key=lambda r: (-here[r] * here[r] / everywhere[r], r))[:MOST]
    return [
        {
            "word": run,
            "contracts": here[run],
            "example": _example(run, seen[run]) if len(run) <= 4 else "",
        }
        for run in best
    ]
