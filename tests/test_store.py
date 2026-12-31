from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import later, make_contract, make_notice

from recompete.matching import rules
from recompete.matching.profile import Profile, save
from recompete.models import Contract
from recompete.sources import Source, SourceError
from recompete.sources.sam import to_utc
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
    with db._only_one(path, "fake") as mine:
        assert mine
        db.initialise(path)
        assert statuses(con) == ["failed", "running"]
    db.initialise(path)  # whoever was working on it has gone
    assert statuses(con) == ["failed", "failed"]


def statuses(con):
    return [r["status"] for r in con.execute("SELECT status FROM sync_runs ORDER BY id")]


def test_two_copies_never_update_one_source_together(path, load):
    with db._only_one(path, "fake"), pytest.raises(SourceError, match="already updating"):
        load([make_notice("a")])
    load([make_notice("a")])


def test_unrelated_notices_that_share_a_number_all_show(load, con):
    def notice(key, title, day, naics, number="S1"):
        return make_notice(key, title=title, posted=day, naics=naics, solicitation=number)

    load(
        [
            notice("roof1", "Roof snow block", "2026-01-01", "332322"),
            notice("roof2", "Roof snow blocks, amended", "2026-01-03", "332322"),
            notice("lift", "Vertical transportation maintenance", "2026-01-02", "238290"),
            notice("award", "Award notice", "2026-01-04", "238290"),
            notice("cot", "Folding cot", "2026-01-01", "337126", "SPE8ED27RXXXX"),
            notice("tent", "Canvas tent", "2026-01-02", "337126", "SPE8ED27RXXXX"),
        ]
    )
    assert set(notices(con)) == {"fake-roof2", "fake-award", "fake-cot", "fake-tent"}
    assert [v["id"] for v in q.get_notice(con, "fake-roof2")["versions"]] == ["fake-roof1"]
    assert [v["id"] for v in q.get_notice(con, "fake-award")["versions"]] == ["fake-lift"]


def test_a_search_says_what_fit_is_hiding(load, con):
    load([make_notice("a"), make_notice("b", title="Roof repair")])
    con.execute("INSERT INTO matches VALUES ('fake-a', 3, 1, '{}', NULL)")

    def count(**f):
        found = q.list_notices(con, q.NoticeFilter(**f), "deadline")
        return found["total"], found["everything"]

    assert count(fit=2) == (1, None)
    assert count(fit=2, q="roof") == (0, 1)
    assert count(q="roof") == (1, None)


class ChangingSource(Source):
    """Contracts from a source that can also report only what changed."""

    key, label, record, scope_id = "fake", "Fake", Contract, "wide"

    def __init__(self, records, changes=(), scope="wide"):
        self.records, self.changes, self.scope_id = records, changes, scope
        self.since = None

    def fetch(self, progress):
        yield from self.records

    def fetch_changes(self, progress, since):
        self.since = since
        yield from self.changes

    def end_dates(self):
        return date(2027, 1, 1), date(2027, 12, 31)


def update(path, source, **options):
    return db.sync(path, source, lambda *_: None, **options)


def test_later_updates_only_fetch_changes(path, con):
    update(path, ChangingSource([make_contract("a"), make_contract("b"), make_contract("c")]))
    source = ChangingSource(
        [],
        [
            make_contract("a", amount=5.0),
            make_contract("b", end_date="2030-01-01"),  # extended out of range
            make_contract("d"),
            make_contract("e", end_date="2030-01-01"),  # never in range
        ],
    )
    result = update(path, source)
    assert source.since == datetime.now(UTC).date()
    assert (result.added, result.changed, result.removed) == (1, 2, 1)
    assert sorted(contracts(con)) == ["fake-a", "fake-c", "fake-d"]


def test_everything_is_fetched_when_asked_or_when_coverage_changed(path):
    records = [make_contract("a")]
    update(path, ChangingSource(records))
    wider = ChangingSource(records, scope="wider")
    update(path, wider)
    assert wider.since is None
    asked = ChangingSource(records, scope="wider")
    update(path, asked, everything=True)
    assert asked.since is None


@pytest.mark.parametrize("days_ago, everything", [(20, False), (40, True)])
def test_everything_is_fetched_again_after_a_month(path, con, days_ago, everything):
    update(path, ChangingSource([make_contract("a")]))
    with con:
        con.execute("UPDATE sync_runs SET started = ?", (later(-days_ago),))
    source = ChangingSource([make_contract("a")])
    update(path, source)
    assert (source.since is None) is everything


def test_a_failure_at_the_end_undoes_what_it_was_doing(load, con, monkeypatch):
    load([make_notice()])

    def fail(con):
        con.execute("DELETE FROM notices")
        raise RuntimeError

    monkeypatch.setattr(db, "mark_latest", fail)
    with pytest.raises(RuntimeError):
        load([make_notice()])
    assert notices(con) == ["fake-n1"]


def test_a_full_download_drops_contracts_no_longer_listed(path, con):
    update(path, ChangingSource([make_contract("a"), make_contract("b", description="ROOFING")]))
    update(path, ChangingSource([make_contract("a")]), everything=True)
    assert contracts(con) == ["fake-a"]
    assert contracts(con, q="roofing") == []


def test_a_cut_off_download_drops_nothing(path, con):
    update(path, ChangingSource([make_contract(x) for x in "abc"]))
    with pytest.raises(SourceError, match="nothing was removed"):
        update(path, ChangingSource([make_contract("a")]), everything=True)
    assert len(contracts(con)) == 3


def test_databases_from_earlier_versions_are_upgraded(path, con):
    with con:
        con.execute("DROP TABLE sync_runs")
        con.execute(
            "CREATE TABLE sync_runs (id INTEGER PRIMARY KEY, source TEXT NOT NULL, "
            "started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL,  -- running, done\n"
            "message TEXT NOT NULL DEFAULT '', added INTEGER NOT NULL DEFAULT 0, "
            "changed INTEGER NOT NULL DEFAULT 0, removed INTEGER NOT NULL DEFAULT 0, "
            "total INTEGER NOT NULL DEFAULT 0\n)"
        )
    db.initialise(path)
    update(path, ChangingSource([make_contract("a")]))


def test_deadlines_stored_by_earlier_versions_are_corrected_once(path, load, con):
    old = {
        "2027-01-15": "2027-01-15T23:59:59Z",
        "2027-01-15T16:00:00": "2027-01-15T16:00:00Z",
        "2027-01-15T16:00:00Z": "2027-01-15T16:00:00Z",
        "2027-01-15T11:00:00-05:00": "2027-01-15T16:00:00Z",
        "": "",
    }
    load([make_notice(str(i), deadline=d, deadline_utc=old[d]) for i, d in enumerate(old)])
    db.initialise(path)
    db.initialise(path)
    found = dict(con.execute("SELECT deadline, deadline_utc FROM notices").fetchall())
    assert found == {d: to_utc(d) for d in old}


def test_each_notice_filter_narrows_the_list(load, con):
    today = date.today()
    load(
        [
            make_notice("a", set_aside_code="SBA", posted=f"{today} 09:00:00"),
            make_notice(
                "b", set_aside_code="WOSB", posted=f"{today - timedelta(days=20)} 09:00:00"
            ),
        ]
    )
    assert notices(con, set_aside=["SBA"]) == ["fake-a"]
    assert notices(con, posted_within=7) == ["fake-a"]
    assert notices(con, posted_within=30) == ["fake-a", "fake-b"]


def test_contracts_can_be_narrowed_by_value(load, con):
    load([make_contract("small", amount=5e4), make_contract("big", amount=5e6)])
    assert contracts(con, min_amount=1e6) == ["fake-big"]
    assert contracts(con, max_amount=1e6) == ["fake-small"]


def test_pages_continue_where_the_last_one_ended(load, con):
    load([make_notice(f"n{i}", deadline_utc=later(i + 1)) for i in range(5)])
    pages = [
        ids(q.list_notices(con, q.NoticeFilter(), "deadline", page, size=2)) for page in (1, 2, 3)
    ]
    assert pages == [["fake-n0", "fake-n1"], ["fake-n2", "fake-n3"], ["fake-n4"]]


def test_the_home_screen_counts_a_week_ahead(load, con):
    posted = {2: later(-20), 6: later(-2), 8: later(-3), 60: later(-1)}
    load([make_notice(str(d), deadline_utc=later(d), posted=posted[d][:10]) for d in posted])
    with con:
        con.execute("INSERT INTO matches SELECT id, 3, 1, '{}', NULL FROM notices")
    home = q.overview(con, 2)
    assert (home["open"], home["due_soon"], home["open_new"]) == (4, 2, 3)


def test_filter_menus_count_what_the_list_shows(load, con):
    load(
        [
            make_notice("a", state="GA", country="USA", set_aside_code="SBA", set_aside="Small"),
            make_notice("award", kind="award", state="OH", country="USA", agency="Agency B"),
            make_notice("abroad", state="GB-LND", country="GBR"),
        ]
    )
    menus = q.notice_facets(con, q.NoticeFilter(stage="all"))
    assert [(s["value"], s["count"]) for s in menus["states"]] == [("GA", 1), ("OH", 1)]
    assert {a["value"]: a["count"] for a in menus["agencies"]} == {"Agency A": 2, "Agency B": 1}
    assert [(s["value"], s["label"]) for s in menus["set_asides"]] == [("SBA", "Small")]
    for stage in ("live", "award"):
        for agency in q.notice_facets(con, q.NoticeFilter(stage=stage))["agencies"]:
            assert agency["count"] == len(notices(con, stage=stage, agency=[agency["value"]]))
    assert q.notice_facets(con, q.NoticeFilter(fit=1))["agencies"] == []


def test_contract_menus_count_what_the_list_shows(load, con):
    load(
        [
            make_contract("ended", end_date="2020-01-31", state="OH"),
            make_contract(
                "ours", end_date="2030-01-31", state="GA", agency="A", funding_agency="B"
            ),
            make_contract("theirs", end_date="2030-02-28", state="GA", agency="B"),
        ],
        full_snapshot=False,
    )
    menus = q.contract_facets(con, q.ContractFilter(ends_from=date(2025, 1, 1)))
    assert [(a["value"], a["count"]) for a in menus["agencies"]] == [("B", 2), ("A", 1)]
    assert [(s["value"], s["count"]) for s in menus["states"]] == [("GA", 2)]


@pytest.mark.parametrize(
    "after, listed",
    [
        ([("special", "other", 5)], "bid"),
        ([("early", "early", 5)], "bid"),
        ([("special", "other", 5), ("second", "other", 5)], "bid"),
        ([("award", "award", 5)], "award"),
        ([("special", "other", 5), ("award", "award", 5)], "award"),
        ([("amended", "open", 20)], "amended"),
        ([("closed", "open", -1)], "closed"),
        ([("closed", "open", -1), ("special", "other", 5)], "special"),
    ],
)
def test_a_bid_stays_listed_until_it_is_replaced(load, con, after, listed):
    """Each case posts more notices under the number of a bid that is open for 10 more days."""
    posted = [("bid", "open", 10), *after]
    load(
        [
            make_notice(
                id,
                kind=kind,
                solicitation="S1",
                posted=f"2026-01-0{n + 1}",
                deadline=later(days),
                deadline_utc=later(days),
            )
            for n, (id, kind, days) in enumerate(posted)
        ]
    )
    assert notices(con, stage="all") == [f"fake-{listed}"]


def test_changed_text_is_recorded(load, con):
    load([make_notice(description="Old scope")])
    load([make_notice(description="New scope")])
    [change] = q.get_notice(con, "fake-n1")["changes"]
    assert (change["field"], change["old"], change["new"]) == (
        "description",
        "Old scope",
        "New scope",
    )


def test_the_latest_change_comes_first(load, con):
    for number, title in enumerate(["First", "Second", "Third"]):
        load([make_notice(title=title)])
        with con:  # all in one second otherwise
            con.execute(
                "UPDATE notice_changes SET at = ? WHERE new = ?", (f"2026-01-0{number + 1}", title)
            )
    assert [c["new"] for c in q.get_notice(con, "fake-n1")["changes"]] == ["Third", "Second"]


def test_stages_keep_awards_and_past_deadlines_apart(load, con):
    load(
        [
            make_notice("award", kind="award", deadline="", deadline_utc=""),
            make_notice("early", kind="early"),
            make_notice("undated", kind="early", deadline="", deadline_utc=""),
            make_notice("over", kind="early", deadline=later(-2), deadline_utc=later(-2)),
        ]
    )
    assert notices(con, stage="award") == ["fake-award"]
    assert notices(con, stage="early") == ["fake-early", "fake-undated"]


def test_lists_come_in_the_order_asked_for(load, con):
    load(
        [
            make_notice("a", title="Help desk", posted="2026-01-01 09:00:00"),
            make_notice("b", description="Help desk, IT support.", posted="2026-01-03 09:00:00"),
            make_notice("c", title="Help desk, IT support", posted="2026-01-02 09:00:00"),
        ]
    )
    ends = {"soon": "2027-01-31", "next": "2027-02-28"}
    work = {"soon": "NETWORK CABLES", "next": "HELP DESK"}
    load(
        [make_contract(id, end_date=ends[id], description=work[id]) for id in ends],
        full_snapshot=False,
    )
    assert notices(con, "newest") == ["fake-b", "fake-c", "fake-a"]
    with con:
        save(con, Profile(keywords=["help desk", "IT support"], naics=["5415"]))
    rules.refresh(con)
    assert notices(con, "fit", fit=1) == ["fake-c", "fake-a", "fake-b"]
    assert contracts(con, "fit", fit=1) == ["fake-next", "fake-soon"]


def test_a_value_range_stops_before_its_upper_end(load, con):
    """The next range starts there, so a contract is in one of them."""
    load([make_contract("a", amount=1_000_000)], full_snapshot=False)
    assert contracts(con, max_amount=1_000_000) == []
    assert contracts(con, min_amount=1_000_000) == ["fake-a"]


def test_the_home_screen_ranks_who_pays(load, con):
    load(
        [
            make_contract("a", end_date=later(60)[:10], agency="Buyer", funding_agency="Payer"),
            make_contract("b", end_date=later(60)[:10], agency="Buyer", amount=5),
        ],
        full_snapshot=False,
    )
    with con:
        save(con, Profile(keywords=["help desk"]))
    rules.refresh(con)
    assert [a["value"] for a in q.overview(con, 1)["agencies"]] == ["Payer", "Buyer"]


def test_the_place_of_the_data_can_be_chosen(monkeypatch, tmp_path):
    monkeypatch.setenv("RECOMPETE_DB", str(tmp_path / "mine.db"))
    assert db.default_path() == tmp_path / "mine.db"
    monkeypatch.delenv("RECOMPETE_DB")
    assert db.default_path().name == "recompete.db"
