"""Different words agencies use for the same work.

Kept short on purpose: each group was checked against real notices and contracts, and a term
belongs only if it nearly always means the same job. "Cleaning services" isn't here because it
also covers laundry and industrial tanks.
"""

from __future__ import annotations

import re

GROUPS = [
    ["janitorial", "custodial"],
    [
        "grounds maintenance",
        "landscaping",
        "landscape maintenance",
        "groundskeeping",
        "lawn care",
        "lawn maintenance",
    ],
    ["help desk", "service desk"],
    ["trash", "refuse", "garbage", "solid waste"],
    ["snow removal", "snow plowing"],
    ["call center", "contact center"],
    ["cybersecurity", "cyber security"],
    ["pest control", "pest management"],
    ["guard services", "security guard"],
    ["tree trimming", "tree pruning"],
    ["roofing", "roof repair", "roof replacement"],
    ["elevator", "vertical transportation"],
    ["portable toilet", "chemical toilet"],
]


def _spans(term: str, group: list[str]) -> list[tuple[int, int]]:
    """Where the term uses the group's words. Overlapping finds become one span."""
    found = sorted(
        m.span()
        for known in group
        for m in re.finditer(
            rf"\b{re.escape(known.removesuffix('s'))}(?:s|es)?\b", term, re.IGNORECASE
        )
    )
    spans: list[tuple[int, int]] = []
    for start, end in found:
        if spans and start < spans[-1][1]:
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
        else:
            spans.append((start, end))
    return spans


def others(term: str) -> list[str]:
    """The same phrase in other words: "trash removal" gives "refuse removal" and so on."""
    found = []
    for group in GROUPS:
        for start, end in _spans(term, group):
            written = term[start:end].lower()
            found += [
                term[:start] + other + term[end:]
                for other in group
                if written not in (other, f"{other}s", f"{other}es")
            ]
    return found
