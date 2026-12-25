import csv

import pytest

from recompete.sources import SourceError
from recompete.sources.sam import parse_row, read_csv, to_utc

ROW = {
    "NoticeId": "abc",
    "Title": " Cloud migration ",
    "Sol#": "S-1",
    "Department/Ind.Agency": "DEPT OF DEFENSE",
    "Type": "Combined Synopsis/Solicitation",
    "PostedDate": "2026-12-23 12:07:29.123",
    "ResponseDeadLine": "2027-01-04T09:00:00-05:00",
    "SetASideCode": '["SBA"]',
    "SetASide": "Total Small Business",
    "Award$": "$251,800.00",
    "Link": "https://sam.gov/x",
    "Description": "Move it",
}


def test_row_becomes_notice():
    n = parse_row(ROW)
    assert (n.id, n.title, n.kind) == ("sam-abc", "Cloud migration", "open")
    assert n.posted == "2026-12-23 12:07:29"
    assert n.deadline_utc == "2027-01-04T14:00:00Z"
    assert (n.set_aside_code, n.set_aside) == ("SBA", "Total Small Business")
    assert n.award_amount == 251800.0


def test_unusable_and_unusual_rows():
    assert parse_row({"NoticeId": "x", "Title": ""}) is None
    assert parse_row(ROW | {"SetASideCode": "NONE"}).set_aside == ""
    assert parse_row(ROW | {"SetASideCode": "[broken"}).set_aside_code == ""
    assert parse_row(ROW | {"Award$": "n/a"}).award_amount is None
    assert parse_row(ROW | {"Type": "Something new"}).kind == "other"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("2026-11-30", "2026-12-01T09:59:59Z"),
        ("2024-11-21T11:12:13-05:00", "2024-11-21T16:12:13Z"),
        ("2027-01-15T16:00:00", "2027-01-16T02:00:00Z"),
        ("2027-01-15T16:00:00Z", "2027-01-15T16:00:00Z"),
        ("soon", ""),
        ("0001-01-01T00:00:00+05:00", ""),
    ],
)
def test_deadlines_compare_in_utc(raw, expected):
    assert to_utc(raw) == expected


def write(path, rows, encoding="utf-8"):
    with path.open("w", newline="", encoding=encoding) as f:
        writer = csv.DictWriter(f, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_mixed_encodings_survive(tmp_path):
    file = write(tmp_path / "a.csv", [ROW | {"Title": "Café DASH"}])
    file.write_bytes(file.read_bytes().replace(b"DASH", b"\x96 base"))
    assert next(read_csv(file)).title == "Café – base"


def test_changed_layout_is_reported(tmp_path):
    with pytest.raises(SourceError, match="changed its file layout"):
        list(read_csv(write(tmp_path / "a.csv", [{"Something": "else"}])))


def test_market_research_is_early_and_contacts_are_kept():
    contact = {
        "PrimaryContactFullname": "Pat Example",
        "PrimaryContactEmail": "pat@example.gov",
        "PrimaryContactPhone": "555-0100",
    }
    n = parse_row(ROW | contact | {"Type": "Sources Sought"})
    assert n.kind == "early"
    assert [n.contact_name, n.contact_email, n.contact_phone] == list(contact.values())
