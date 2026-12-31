import json
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from recompete.sources import SourceError, usaspending
from recompete.sources.usaspending import Scope, UsaSpendingSource, cursor_date, date_slices


def test_cursor_goes_back_as_a_date():
    assert cursor_date("1811808000000") == "2027-06-01"
    assert cursor_date("2027-06-01") == "2027-06-01"


def test_date_slices_cover_every_day_once():
    slices = date_slices(date(2026, 11, 15), date(2027, 1, 10))
    assert slices == [
        (date(2026, 11, 15), date(2026, 11, 15)),
        (date(2026, 11, 16), date(2026, 11, 30)),
        (date(2026, 12, 1), date(2026, 12, 15)),
        (date(2026, 12, 16), date(2026, 12, 31)),
        (date(2027, 1, 1), date(2027, 1, 10)),
    ]


class FakeApi:
    """Behaves like the real endpoint, including rejecting its own cursor format."""

    def __init__(self, days):
        today = date.today()
        self.rows = sorted(
            (((today + timedelta(days=d)).isoformat(), i) for i, d in enumerate(days)),
            reverse=True,
        )

    def __call__(self, request):
        body = json.loads(request.content)
        value = body["last_record_sort_value"]
        if value.isdigit():
            return httpx.Response(503)
        after = [r for r in self.rows if r < (value, body["last_record_unique_id"])]
        page = after[: body["limit"]]
        stamp, uid = "None", None
        if page:
            moment = datetime.fromisoformat(page[-1][0]).replace(tzinfo=UTC)
            stamp, uid = str(int(moment.timestamp() * 1000)), page[-1][1]
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "generated_internal_id": f"A{i}",
                        "End Date": end,
                        "NAICS": {"code": "541512", "description": "DESIGN"},
                        "PSC": None,
                    }
                    for end, i in page
                ],
                "page_metadata": {
                    "hasNext": len(after) > len(page),
                    "last_record_sort_value": stamp,
                    "last_record_unique_id": uid,
                },
            },
        )


def fetch(handler, **scope):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return list(UsaSpendingSource(Scope(**scope), client).fetch(lambda *_: None))


def test_window_is_complete_and_exact(monkeypatch):
    monkeypatch.setattr(usaspending, "PAGE_SIZE", 7)
    days = [*range(-40, 100), 30, 30, 30]
    got = fetch(FakeApi(days), days_back=30, days_ahead=60)
    assert sorted(c.native_id for c in got) == sorted(
        f"A{i}" for i, d in enumerate(days) if -30 <= d <= 60
    )
    assert got[0].naics_label == "DESIGN"
    assert got[0].psc == ""


def test_server_trouble_is_retried_then_reported(monkeypatch):
    monkeypatch.setattr(usaspending.time, "sleep", lambda _: None)
    with pytest.raises(SourceError, match="HTTP 503"):
        fetch(lambda _: httpx.Response(503), days_back=0, days_ahead=1)


def test_small_contracts_are_asked_for():
    asked = []

    def handler(request):
        asked.append(json.loads(request.content)["filters"]["award_amounts"])
        return httpx.Response(200, json={"results": [], "page_metadata": {"hasNext": False}})

    fetch(handler, days_back=0, days_ahead=1)
    assert asked[0] == [{"lower_bound": 25_000}]


def test_changes_ask_for_recent_days_late_defense_days_and_the_new_edge():
    asked = []

    def handler(request):
        asked.append(json.loads(request.content))
        return httpx.Response(200, json={"results": [], "page_metadata": {"hasNext": False}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    today = date.today()
    since = today - timedelta(days=2)
    list(UsaSpendingSource(Scope(), client).fetch_changes(lambda *_: None, since))

    def modified(defense):
        return {
            f["time_period"][0]["start_date"]
            for f in (a["filters"] for a in asked)
            if "date_type" in f["time_period"][0] and ("agencies" in f) == defense
        }

    def ago(*days):
        return {(today - timedelta(days=d)).isoformat() for d in days}

    assert modified(defense=False) == ago(*range(7))
    assert modified(defense=True) == ago(*range(89, 97))
    edges = [a for a in asked if "date_type" not in a["filters"]["time_period"][0]]
    assert (
        max(a["last_record_sort_value"] for a in edges) == (today + timedelta(days=366)).isoformat()
    )


def test_walking_stops_at_contracts_without_an_end_date():
    row = {"generated_internal_id": "A", "End Date": None}
    meta = {"hasNext": True, "last_record_sort_value": None, "last_record_unique_id": 5}
    page = {"results": [row], "page_metadata": meta}
    assert fetch(lambda _: httpx.Response(200, json=page), days_back=0, days_ahead=1) == []


def test_the_program_can_stop_during_a_download():
    """Python waits for a thread pool's workers when it exits, so there must be none."""
    script = """
import threading, time
from recompete.sources.usaspending import UsaSpendingSource
def endless(self, *_):
    while True:
        time.sleep(0.05)
        yield []
UsaSpendingSource._walk = endless
download = lambda: list(UsaSpendingSource().fetch(lambda *_: None))
threading.Thread(target=download, daemon=True).start()
time.sleep(0.5)
"""
    subprocess.run([sys.executable, "-c", script], timeout=15, check=True)


def test_a_refusal_is_reported_at_once():
    asked = []

    def refuse(request):
        asked.append(request)
        return httpx.Response(403)

    with pytest.raises(SourceError, match="HTTP 403"):
        fetch(refuse, days_back=0, days_ahead=0)  # one day, so one request
    assert len(asked) == 1


def test_only_services_are_asked_for_and_the_state_is_kept():
    filters = []

    def handler(request):
        filters.append(json.loads(request.content)["filters"])
        row = {
            "generated_internal_id": "A1",
            "End Date": date.today().isoformat(),
            "Place of Performance State Code": "OH",
        }
        last = {"hasNext": False, "last_record_sort_value": "None", "last_record_unique_id": None}
        return httpx.Response(200, json={"results": [row], "page_metadata": last})

    [found] = {c.id: c for c in fetch(handler, days_back=0, days_ahead=0)}.values()
    assert found.state == "OH"
    assert all(f["psc_codes"] for f in filters)
