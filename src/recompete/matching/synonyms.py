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


def others(term: str) -> list[str]:
    """The same phrase in other words: "trash removal" gives "refuse removal" and so on."""
    found = []
    for group in GROUPS:
        for known in group:
            swap = re.compile(rf"\b{re.escape(known)}(?:s|es)?\b", re.IGNORECASE)
            if swap.search(term):
                found += [swap.sub(other, term) for other in group if other != known]
                break
    return found
