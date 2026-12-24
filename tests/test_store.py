from datetime import date

import pytest
from conftest import later, make_contract, make_notice

from recompete.sources import SourceError
from recompete.store import db
from recompete.store import queries as q


def ids(result):
    return [i["id"] for i in result["items"]]


def notices(con, sort="deadline", **f):
    return ids(q.list_notices(con, q.NoticeFilter(**f), sort, 1))


def contracts(con, sort="ending", **f):
    return ids(q.list_contracts(con, q.ContractFilter(**f), sort, 1))


def test_second_sync_records_what_changed(load, con):
    a, b = make_notice("a", deadline="2027-01-01"), make_notice("b")
    first = load([a, b])
    assert (first.added, first.changed, first.total) == (2, 0, 2)
    second = load([make_notice("a", deadline="2027-02-01"), b])
    assert (second.added, second.changed, second.removed) == (0, 1, 0)
    [change] = q.get_notice(con, "fake-a")["changes"]
    assert (change["field"], change["old"], change["new"]) == (
        "deadline",
        "2027-01-01",
        "2027-02-01",
    )


def test_missing_notices_are_retired_and_can_return(load, con):
    load([make_notice("a"), make_notice("b")])
    assert load([make_notice("a")]).removed == 1
    assert notices(con) == ["fake-a"]
    load([make_notice("a"), make_notice("b")])
    assert len(notices(con)) == 2


def test_cut_off_file_removes_nothing(load, con):
    load([make_notice(str(i)) for i in range(10)])
    with pytest.raises(SourceError, match="much smaller"):
        load([make_notice("1")])
    assert len(notices(con)) == 10


def test_failed_sync_is_recorded_and_retires_nothing(load, con):
    load([make_notice("a"), make_notice("b")])
    with pytest.raises(SourceError):
        load([make_notice("a")], error=SourceError("Site is down"))
    assert len(notices(con)) == 2
    run = q.last_runs(con)["fake"]
    assert (run["status"], run["message"]) == ("failed", "Site is down")
    assert run["last_success"]


def test_only_the_newest_amendment_is_listed(load, con):
    load(
        [
            make_notice("old", solicitation="S1", posted="2026-01-01"),
            make_notice("new", solicitation="S1", posted="2026-02-01"),
            make_notice("other", solicitation="S1", posted="2026-01-01", agency="Agency B"),
            make_notice("x"),
            make_notice("y"),
        ]
    )
    assert set(notices(con)) == {"fake-new", "fake-other", "fake-x", "fake-y"}
    assert [v["id"] for v in q.get_notice(con, "fake-new")["versions"]] == ["fake-old"]


def test_open_means_you_can_still_bid(load, con):
    load(
        [
            make_notice("live"),
            make_notice("closed", deadline_utc=later(-1)),
            make_notice("undated", deadline_utc=""),
            make_notice("early", kind="early", deadline_utc=""),
        ]
    )
    assert notices(con, stage="open") == ["fake-live"]
    assert notices(con, stage="early") == ["fake-early"]
    assert set(notices(con)) == {"fake-live", "fake-early"}
    assert notices(con, due_within=5) == []


def test_filters_and_search(load, con):
    load(
        [
            make_notice("a", naics="541512", state="GA"),
            make_notice("b", naics="236220", title="Roof repair", description="Fix the roof"),
        ]
    )
    assert notices(con, naics=["54"]) == ["fake-a"]
    assert notices(con, state=["GA"]) == ["fake-a"]
    assert notices(con, q="roofs") == ["fake-b"]
    assert notices(con, q="netw") == ["fake-a"]
    assert notices(con, q='"support network"') == []


@pytest.mark.parametrize("text", ['"', "AND", "a* OR (", "title:x", "-", "'; DROP", "C++ / .NET"])
def test_odd_searches_never_fail(load, con, text):
    load([make_notice("a")])
    notices(con, q=text)


def test_search_index_follows_edits(load, con):
    load([make_notice("a", title="Painting")])
    load([make_notice("a", title="Plumbing")])
    assert notices(con, q="painting") == []
    assert notices(con, q="plumbing") == ["fake-a"]


def test_agency_filter_finds_the_payer_too(load, con):
    load(
        [
            make_contract("a", funding_agency="Department of Defense"),
            make_contract("b", agency="Department of Defense", amount=5e6),
            make_contract("c"),
        ],
        full_snapshot=False,
    )
    assert contracts(con, sort="value", agency=["Department of Defense"]) == ["fake-b", "fake-a"]


def test_timeline_ignores_the_date_it_helps_choose(load, con):
    load(
        [make_contract("a"), make_contract("b", end_date="2027-04-02", amount=None)],
        full_snapshot=False,
    )
    f = q.ContractFilter(ends_from=date(2027, 4, 1))
    assert ids(q.list_contracts(con, f, "ending", 1)) == ["fake-b"]
    assert [m["month"] for m in q.contract_timeline(con, f)] == ["2027-03", "2027-04"]


def test_starting_up_leaves_a_live_sync_alone(path, con):
    for started in ("2020-01-01T00:00:00Z", db.now()):
        con.execute(
            "INSERT INTO sync_runs (source, started, status) VALUES ('fake', ?, 'running')",
            (started,),
        )
    con.commit()
    db.initialise(path)
    rows = con.execute("SELECT status FROM sync_runs ORDER BY id").fetchall()
    assert [r["status"] for r in rows] == ["failed", "running"]
