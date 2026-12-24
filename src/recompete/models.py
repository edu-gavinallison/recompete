"""The shapes every source converts its own records into."""

from __future__ import annotations

from dataclasses import dataclass

# What a notice means to someone looking for work.
OPEN = "open"  # you can submit a bid or proposal
EARLY = "early"  # market research or advance notice; no bid yet
AWARD = "award"  # already won by someone
OTHER = "other"


@dataclass(slots=True)
class Notice:
    source: str
    native_id: str
    title: str
    kind: str
    type_label: str
    url: str
    posted: str  # ISO date, or datetime with offset
    deadline: str = ""  # as published; may be a date or a datetime with offset
    deadline_utc: str = ""  # comparable form of deadline, UTC
    solicitation: str = ""
    agency: str = ""
    subagency: str = ""
    office: str = ""
    set_aside_code: str = ""
    set_aside: str = ""
    naics: str = ""
    psc: str = ""
    state: str = ""  # place of performance
    city: str = ""
    country: str = ""
    description: str = ""
    award_number: str = ""
    award_amount: float | None = None
    awardee: str = ""
    contact_name: str = ""
    contact_email: str = ""
    contact_phone: str = ""

    @property
    def id(self) -> str:
        return f"{self.source}-{self.native_id}"


@dataclass(slots=True)
class Contract:
    source: str
    native_id: str
    award_id: str
    incumbent: str
    url: str
    end_date: str
    start_date: str = ""
    amount: float | None = None
    description: str = ""
    agency: str = ""
    subagency: str = ""
    funding_agency: str = ""
    funding_subagency: str = ""
    naics: str = ""
    naics_label: str = ""
    psc: str = ""
    psc_label: str = ""
    state: str = ""
    award_type: str = ""
    last_modified: str = ""

    @property
    def id(self) -> str:
        return f"{self.source}-{self.native_id}"
