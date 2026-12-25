"""SAM.gov contract opportunities, from the daily public bulk file.

The search API needs a key and allows few requests a day. The bulk file has
every active notice, needs no key, and is rebuilt each night.
"""

from __future__ import annotations

import codecs
import csv
import json
import re
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import httpx

from recompete.models import AWARD, EARLY, OPEN, OTHER, Notice
from recompete.sources.base import USER_AGENT, Progress, Source, SourceError

BULK_URL = (
    "https://sam.gov/api/prod/fileextractservices/v1/api/download/"
    "Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv?privacy=Public"
)

KINDS = {
    "solicitation": OPEN,
    "combined synopsis/solicitation": OPEN,
    "sources sought": EARLY,
    "presolicitation": EARLY,
    "award notice": AWARD,
}

REQUIRED = {"NoticeId", "Title", "Type", "PostedDate", "ResponseDeadLine", "Link", "Description"}


def _cp1252_fallback(err: UnicodeError):
    """The file is mostly UTF-8 with stray Windows-1252 bytes mixed in."""
    if not isinstance(err, UnicodeDecodeError):
        raise err
    bad = err.object[err.start : err.end]
    return bad.decode("cp1252", "replace"), err.end


codecs.register_error("cp1252_fallback", _cp1252_fallback)


# Some deadlines leave out the time zone. In Hawaii each hour comes last of all the states, so
# reading them there never hides a notice that can still be answered.
LAST_ZONE = timezone(timedelta(hours=-10))


def to_utc(value: str) -> str:
    """Comparable UTC timestamp. A bare date counts as open until that day ends."""
    value = value.strip()
    if not value:
        return ""
    try:
        if len(value) == 10:
            value += "T23:59:59"
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return ""
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LAST_ZONE)
    try:
        return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, ValueError):
        return ""


def _set_aside_code(raw: str) -> str:
    """Some rows wrap the code in a JSON list: '["SBA"]'."""
    raw = raw.strip()
    if raw.startswith("["):
        try:
            items = json.loads(raw)
            raw = str(items[0]) if items else ""
        except (json.JSONDecodeError, TypeError):
            raw = ""
    return "" if raw.upper() == "NONE" else raw


def _money(raw: str) -> float | None:
    digits = re.sub(r"[^\d.]", "", raw)
    try:
        return float(digits) if digits else None
    except ValueError:
        return None


def parse_row(row: dict[str, str]) -> Notice | None:
    def get(key: str) -> str:
        return (row.get(key) or "").strip()

    if not get("NoticeId") or not get("Title"):
        return None
    set_aside_code = _set_aside_code(get("SetASideCode"))
    return Notice(
        source="sam",
        native_id=get("NoticeId"),
        title=get("Title"),
        kind=KINDS.get(get("Type").lower(), OTHER),
        type_label=get("Type"),
        url=get("Link"),
        posted=get("PostedDate")[:19],
        deadline=get("ResponseDeadLine"),
        deadline_utc=to_utc(get("ResponseDeadLine")),
        solicitation=get("Sol#"),
        agency=get("Department/Ind.Agency"),
        subagency=get("Sub-Tier"),
        office=get("Office"),
        set_aside_code=set_aside_code,
        set_aside=get("SetASide") if set_aside_code else "",
        naics=get("NaicsCode"),
        psc=get("ClassificationCode"),
        state=get("PopState"),
        city=get("PopCity"),
        country=get("PopCountry"),
        description=get("Description"),
        award_number=get("AwardNumber"),
        award_amount=_money(get("Award$")),
        awardee=get("Awardee"),
        contact_name=get("PrimaryContactFullname"),
        contact_email=get("PrimaryContactEmail"),
        contact_phone=get("PrimaryContactPhone"),
    )


def read_csv(path: Path, progress: Progress | None = None) -> Iterator[Notice]:
    csv.field_size_limit(10_000_000)
    size = path.stat().st_size or 1
    with path.open("rb") as raw:
        text = codecs.getreader("utf-8")(raw, errors="cp1252_fallback")
        reader = csv.DictReader(text)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise SourceError(
                f"SAM.gov changed its file layout (missing: {', '.join(sorted(missing))}). "
                "Check for a newer version of Recompete."
            )
        for i, row in enumerate(reader):
            if progress and i % 5000 == 0:
                progress("Reading notices", 0.5 + 0.5 * min(raw.tell() / size, 1))
            notice = parse_row(row)
            if notice:
                yield notice


class SamSource(Source):
    key = "sam"
    label = "SAM.gov notices"
    record = Notice
    full_snapshot = True

    def fetch(self, progress: Progress) -> Iterator[Notice]:
        with tempfile.TemporaryDirectory(prefix="recompete-") as folder:
            path = Path(folder) / "opportunities.csv"
            self._download(path, progress)
            yield from read_csv(path, progress)

    def _download(self, path: Path, progress: Progress) -> None:
        progress("Downloading from SAM.gov", 0)
        try:
            with httpx.stream(
                "GET",
                BULK_URL,
                follow_redirects=True,
                timeout=60,
                headers={"User-Agent": USER_AGENT},
            ) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                done = shown = 0
                with path.open("wb") as out:
                    for chunk in response.iter_bytes(1 << 20):
                        out.write(chunk)
                        done += len(chunk)
                        if done - shown >= 5_000_000:
                            shown = done
                            progress(
                                f"Downloading from SAM.gov, {done // 1_000_000} MB",
                                0.5 * done / total if total else None,
                            )
        except httpx.HTTPError as err:
            raise SourceError(f"SAM.gov's download didn't finish ({err}). Try again.") from err
