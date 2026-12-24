"""Tells amendments of one notice from unrelated notices that share its number.

Agencies sometimes reuse a solicitation number, or post under a placeholder such as
SPE8ED27RXXXX. Showing only the newest would then hide real work.
"""

from __future__ import annotations

import re

# Words that say nothing about which piece of work a notice is for.
COMMON = re.compile(
    r"\b(?:and|for|the|services?|support|maintenance|repair|equipment|new|notice|amendment|"
    r"solicitation|synopsis|combined|intent|award|sole|sources?|sought|request|proposal|quote|"
    r"rfi|rfp|rfq|purchase|contract)\b"
)


def _words(title: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z0-9]{3,}", COMMON.sub(" ", title.lower()))}


def same_notice(one, two) -> bool:
    """Whether two notices with the same number and agency are versions of one notice."""
    if _words(one["title"]) & _words(two["title"]):
        return True
    if re.search(r"XX", one["solicitation"], re.IGNORECASE):
        return False
    # "Award notice" says nothing about the work, so a shared industry is enough.
    return not one["naics"] or not two["naics"] or one["naics"] == two["naics"]


def split(notices: list) -> list[list]:
    """Group notices that share a number. Keeps the order given, newest first."""
    groups: list[list] = []
    for notice in notices:
        for group in groups:
            if any(same_notice(notice, other) for other in group):
                group.append(notice)
                break
        else:
            groups.append([notice])
    return groups
