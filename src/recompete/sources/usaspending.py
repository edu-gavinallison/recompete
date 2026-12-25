"""Federal contracts nearing their end date, from USAspending.gov.

USAspending has millions of contracts, no end-date filter, and stops ordinary
paging at 10,000 rows. It does accept a "start after this row" cursor, so we
sort by end date and start the cursor at the date we want.

One quirk: the API returns the cursor's date as epoch milliseconds, but only
accepts an ISO date back. Sending its own value returns HTTP 503.

Later updates ask only for what changed. The Department of Defense publishes its
contracts 90 days late but keeps the original change date, so its changes have to
be looked for 90 days back.
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx

from recompete.models import Contract
from recompete.sources.base import USER_AGENT, Progress, Source, SourceError

URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
PAGE_SIZE = 100
WORKERS = 8
# Later than any contract ends, for walking every end date.
FAR_FUTURE = date(2200, 1, 1)
DEFENSE = [{"type": "awarding", "tier": "toptier", "name": "Department of Defense"}]
DEFENSE_DELAY = 90
# Changes can take a few days to be published, so look a little further back.
OVERLAP = 4
FIELDS = [
    "Award ID",
    "Recipient Name",
    "Start Date",
    "End Date",
    "Award Amount",
    "Description",
    "NAICS",
    "PSC",
    "Awarding Agency",
    "Awarding Sub Agency",
    "Funding Agency",
    "Funding Sub Agency",
    "Place of Performance State Code",
    "Last Modified Date",
    "Contract Award Type",
]


@dataclass(slots=True)
class Scope:
    """How much of USAspending to pull. Wider means slower."""

    days_back: int = 90
    days_ahead: int = 365
    # Agencies generally have to advertise work worth more than this.
    min_amount: int = 25_000
    naics: tuple[str, ...] = ()
    services_only: bool = True


def cursor_date(value: object) -> str:
    """Convert the epoch milliseconds the API returns to the date it accepts."""
    text = str(value)
    if text.lstrip("-").isdigit():
        return datetime.fromtimestamp(int(text) / 1000, UTC).date().isoformat()
    return text[:10]


def date_slices(start: date, end: date) -> list[tuple[date, date]]:
    """Split start..end (inclusive) into half months, earliest first."""
    slices = []
    while start <= end:
        if start.day <= 15:
            last = start.replace(day=15)
        else:
            last = (start.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        last = min(end, last)
        slices.append((start, last))
        start = last + timedelta(days=1)
    return slices


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _pair(value: object) -> tuple[str, str]:
    if isinstance(value, dict):
        return str(value.get("code") or ""), str(value.get("description") or "")
    return str(value or ""), ""


def parse_award(row: dict) -> Contract | None:
    native_id, end = row.get("generated_internal_id"), row.get("End Date")
    if not native_id or not end:
        return None
    naics, naics_label = _pair(row.get("NAICS"))
    psc, psc_label = _pair(row.get("PSC"))
    return Contract(
        source="usaspending",
        native_id=native_id,
        award_id=row.get("Award ID") or "",
        incumbent=row.get("Recipient Name") or "",
        url=f"https://www.usaspending.gov/award/{native_id}",
        start_date=row.get("Start Date") or "",
        end_date=end,
        amount=row.get("Award Amount"),
        description=row.get("Description") or "",
        agency=row.get("Awarding Agency") or "",
        subagency=row.get("Awarding Sub Agency") or "",
        funding_agency=row.get("Funding Agency") or "",
        funding_subagency=row.get("Funding Sub Agency") or "",
        naics=naics,
        naics_label=naics_label,
        psc=psc,
        psc_label=psc_label,
        state=row.get("Place of Performance State Code") or "",
        award_type=row.get("Contract Award Type") or "",
        last_modified=(row.get("Last Modified Date") or "")[:10],
    )


class UsaSpendingSource(Source):
    key = "usaspending"
    label = "USAspending contracts"
    record = Contract

    def __init__(self, scope: Scope | None = None, client: httpx.Client | None = None):
        self.scope = scope or Scope()
        self._client = client

    def _filters(self, today: date) -> dict:
        filters: dict = {
            "award_type_codes": ["A", "B", "C", "D"],
            # Matches contracts with any activity in this period.
            "time_period": [
                {
                    "start_date": (today - timedelta(days=3 * 365)).isoformat(),
                    "end_date": today.isoformat(),
                }
            ],
            "award_amounts": [{"lower_bound": self.scope.min_amount}],
        }
        if self.scope.naics:
            filters["naics_codes"] = list(self.scope.naics)
        if self.scope.services_only:
            filters["psc_codes"] = {"require": [["Service"]]}
        return filters

    def _post(self, client: httpx.Client, body: dict) -> dict:
        problem = ""
        for attempt in range(4):
            if attempt:
                time.sleep(2**attempt)
            try:
                response = client.post(URL, json=body)
            except httpx.HTTPError as err:
                problem = type(err).__name__
                continue
            if response.status_code == 200:
                return response.json()
            problem = f"HTTP {response.status_code}"
            if response.status_code < 500 and response.status_code != 429:
                break
        raise SourceError(f"USAspending didn't answer ({problem}). Try again in a few minutes.")

    def _walk(
        self,
        client: httpx.Client,
        filters: dict,
        first: date,
        last: date,
        stop: threading.Event,
    ) -> Iterator[list[Contract]]:
        """Pages of contracts ending first..last, newest end date first."""
        sort_value, unique_id, page = (last + timedelta(days=1)).isoformat(), 0, 2
        while not stop.is_set():
            data = self._post(
                client,
                {
                    "filters": filters,
                    "fields": FIELDS,
                    "limit": PAGE_SIZE,
                    "page": page,
                    "sort": "End Date",
                    "order": "desc",
                    "last_record_sort_value": sort_value,
                    "last_record_unique_id": unique_id,
                },
            )
            rows = data.get("results") or []
            found = [c for c in map(parse_award, rows) if c]
            yield [c for c in found if first.isoformat() <= c.end_date <= last.isoformat()]
            meta = data.get("page_metadata") or {}
            past_start = bool(found) and found[-1].end_date < first.isoformat()
            if not rows or past_start or not meta.get("hasNext"):
                return
            if not rows[-1].get("End Date"):
                return  # only contracts without an end date are left
            following = (cursor_date(meta["last_record_sort_value"]), meta["last_record_unique_id"])
            if following == (sort_value, unique_id):
                raise SourceError("USAspending repeated a page. Try again in a few minutes.")
            sort_value, unique_id = following
            page += 1

    @property
    def scope_id(self) -> str:
        return repr(self.scope)

    def end_dates(self) -> tuple[date, date]:
        today = date.today()
        return (
            today - timedelta(days=self.scope.days_back),
            today + timedelta(days=self.scope.days_ahead),
        )

    def fetch(self, progress: Progress) -> Iterator[Contract]:
        filters = self._filters(date.today())
        jobs = [(filters, *bounds) for bounds in date_slices(*self.end_dates())]
        return self._run(jobs, progress, "expiring contracts")

    def fetch_changes(self, progress: Progress, since: date) -> Iterator[Contract]:
        today = date.today()
        filters = self._filters(today)

        def changed_on(day: date) -> dict:
            period = {"start_date": day.isoformat(), "end_date": day.isoformat()}
            return filters | {"time_period": [period | {"date_type": "last_modified_date"}]}

        # Every end date, so that contracts moved out of range are noticed too.
        everything = (date.min, FAR_FUTURE)
        overlap = timedelta(days=OVERLAP)
        jobs = [(changed_on(d), *everything) for d in days(since - overlap, today)]
        published = timedelta(days=DEFENSE_DELAY)
        jobs += [
            (changed_on(d) | {"agencies": DEFENSE}, *everything)
            for d in days(since - published - overlap, today - published + timedelta(days=1))
        ]
        # Contracts that didn't change but now end within range.
        edge = self.end_dates()[1]
        reached = since + timedelta(days=self.scope.days_ahead - 1)
        jobs += [(filters, *bounds) for bounds in date_slices(reached, edge)]
        return self._run(jobs, progress, "changed contracts")

    def _run(
        self, jobs: list[tuple[dict, date, date]], progress: Progress, noun: str
    ) -> Iterator[Contract]:
        """Walk several sets of contracts at once."""
        client = self._client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
        results: queue.Queue = queue.Queue(maxsize=50)
        stop = threading.Event()
        waiting: queue.SimpleQueue[tuple[dict, date, date]] = queue.SimpleQueue()
        for job in jobs:
            waiting.put(job)

        def work() -> None:
            while not stop.is_set():
                try:
                    job = waiting.get_nowait()
                except queue.Empty:
                    return
                try:
                    for batch in self._walk(client, *job, stop):
                        results.put(batch)
                    results.put(None)
                except Exception as err:  # handed to the consumer, which re-raises it
                    results.put(err)

        progress(f"Asking USAspending for {noun}", 0)
        # Daemon threads, because Python waits for a thread pool's before it exits.
        # A download can take half an hour, and Ctrl+C has to stop it at once.
        try:
            for _ in range(min(WORKERS, len(jobs))):
                threading.Thread(target=work, name="usaspending", daemon=True).start()
            finished = count = 0
            while finished < len(jobs):
                item = results.get()
                if isinstance(item, Exception):
                    raise item
                if item is None:
                    finished += 1
                else:
                    count += len(item)
                    yield from item
                progress(f"Found {count:,} {noun}", finished / len(jobs))
        finally:
            stop.set()
            # Unblock any worker waiting for room in the queue.
            while not results.empty():
                results.get_nowait()
            if self._client is None:
                client.close()
