"""Uses the grades AI has given to contracts. ai/grading.py asks for them."""

from __future__ import annotations

import hashlib
import sqlite3
from typing import TYPE_CHECKING

from recompete.matching.profile import Profile

if TYPE_CHECKING:
    from recompete.matching.rules import Match

# From this grade up. Chosen on ten companies' real contracts, December 2026.
STRONG_FROM, GOOD_FROM = 70, 50
MOST_TEXT = 400  # characters of a description
# Raise this when the instructions in ai/grading.py change, so that old grades aren't mixed in.
VERSION = 1


def _short(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def about(p: Profile) -> str:
    """The company, with examples if it gave any. A website often leaves out work it does."""
    said = f"<company>\n{p.summary}\nWork it names: {', '.join(p.keywords)}\n</company>"
    if p.wanted:
        said += (
            "\n\n<would_bid>\nThese are contracts the company won earlier or would bid on. They "
            "show the work it really does, which its description may leave out. It may also want "
            "work that isn't shown here.\n"
            + "\n".join(f"- {w}" for w in p.wanted)
            + "\n</would_bid>"
        )
    if p.unwanted:
        said += (
            "\n\n<would_not_bid>\nThe company said it would not bid on these.\n"
            + "\n".join(f"- {w}" for w in p.unwanted)
            + "\n</would_not_bid>"
        )
    return said


def company(p: Profile) -> str:
    """Grades belong to one description of a company. A changed one needs new grades."""
    return _short(f"{VERSION}\n{about(p)}")


def work(r: sqlite3.Row) -> tuple[str, str]:
    """What the model reads about a contract, and a short key for it.

    It never says who holds the contract or what it's worth.
    """
    said = " ".join(r["description"].split())[:MOST_TEXT] or "No description"
    text = f"{said} | category: {r['psc_label']} | industry: {r['naics_label']}"
    return _short(text), text


def known(con: sqlite3.Connection, p: Profile) -> dict[str, int]:
    return {
        r["work"]: r["grade"]
        for r in con.execute("SELECT work, grade FROM grades WHERE company = ?", (company(p),))
    }


def level(grade: int) -> int:
    return 3 if grade >= STRONG_FROM else 2 if grade >= GOOD_FROM else 1


def apply(con: sqlite3.Connection, p: Profile, matches: list[Match]) -> list[Match]:
    """A grade replaces the level the rules gave. Contracts without one keep theirs."""
    if not (graded := known(con, p)):
        return matches
    found = {m.record_id: m for m in matches}
    for r in con.execute("SELECT id, description, psc_label, naics_label FROM contracts"):
        if (m := found.get(r["id"])) and (grade := graded.get(work(r)[0])) is not None:
            m.grade, m.level = grade, level(grade)
    return matches
