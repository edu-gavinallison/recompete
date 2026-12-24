from datetime import UTC, datetime, timedelta

import pytest

from recompete.models import Contract, Notice
from recompete.sources.base import Source
from recompete.store import db


def later(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_notice(native_id="n1", **values) -> Notice:
    defaults = {
        "source": "fake",
        "title": "Network support services",
        "kind": "open",
        "type_label": "Solicitation",
        "url": "https://example.gov/1",
        "posted": "2026-01-01 09:00:00",
        "deadline": later(10),
        "deadline_utc": later(10),
        "agency": "Agency A",
    }
    return Notice(native_id=native_id, **(defaults | values))


def make_contract(native_id="c1", **values) -> Contract:
    defaults = {
        "source": "fake",
        "award_id": "W123",
        "incumbent": "ACME LLC",
        "url": "https://example.gov/c1",
        "end_date": "2027-03-31",
        "amount": 2_000_000.0,
        "description": "HELP DESK SUPPORT",
        "agency": "General Services Administration",
        "naics": "541512",
    }
    return Contract(native_id=native_id, **(defaults | values))


class FakeSource(Source):
    key, label = "fake", "Fake"

    def __init__(self, records, full_snapshot=True, error=None):
        self.records, self.full_snapshot, self.error = records, full_snapshot, error
        self.record = type(records[0]) if records else Notice

    def fetch(self, progress):
        yield from self.records
        if self.error:
            raise self.error


@pytest.fixture
def path(tmp_path):
    file = tmp_path / "test.db"
    db.initialise(file)
    return file


@pytest.fixture
def load(path):
    def run(records, **options):
        return db.sync(path, FakeSource(records, **options), lambda *_: None)

    return run


@pytest.fixture
def con(path):
    connection = db.connect(path)
    yield connection
    connection.close()
