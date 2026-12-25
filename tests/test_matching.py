import pytest
from conftest import later, make_contract, make_notice
from pydantic import ValidationError

from recompete.matching import rules, synonyms
from recompete.matching.places import ABROAD, mentioned_states, named_states, stated_places
from recompete.matching.profile import Profile, save
from recompete.store import db, queries

IT = {"keywords": ["help desk", "managed services", "IT support"], "naics": ["5415"]}


@pytest.fixture
def score(con, load):
    def run(record, **profile):
        load([record])
        match = rules.match_notices if hasattr(record, "title") else rules.match_contracts
        found = match(con, Profile(**(IT | profile)))
        return found[0] if found else None

    return run


@pytest.mark.parametrize(
    "values, level",
    [
        ({"title": "Help desk services", "naics": "541512"}, 3),
        ({"title": "Help desk services", "naics": "561210"}, 2),
        ({"title": "Operations", "description": "Runs a help desk.", "naics": "541512"}, 2),
        ({"title": "Operations", "naics": "541512"}, 1),
        ({"title": "Operations", "description": "Help desk and managed services."}, 1),
        ({"title": "Operations", "description": "Runs a help desk."}, None),
        # Boilerplate in the text of a notice for something else entirely.
        (
            {"title": "Pump", "description": "Help desk, managed services.", "naics": "333914"},
            None,
        ),
    ],
)
def test_levels_follow_the_published_rules(score, values, level):
    match = score(make_notice(**values))
    assert (match.level if match else None) == level


@pytest.mark.parametrize(
    "term, text, found",
    [
        ("managed services", "Managed Service provider", True),
        ("managed services", "Asbestos management services", False),
        ("facility", "FACILITIES repair", True),
        ("IT support", "IT SUPPORT SERVICES", True),
        ("IT support", "make it support the load", False),
        ("help desk", "Help-desk staffing", True),
        ("c++ (17)", "Uses C++ 17", True),
    ],
)
def test_wording(term, text, found):
    assert bool(rules.wording(term).search(text)) is found


def test_excluded_words_and_places_leave_records_out(score):
    notice = make_notice(title="Help desk", state="TX", country="USA")
    assert score(notice, states=["TX"])
    assert score(notice, states=["FL"]) is None
    assert score(notice, exclude=["desk"]) is None
    assert score(make_notice(title="Help desk"), states=["FL"])  # no place stated


def test_set_asides_follow_certifications():
    assert rules.may_bid("SDVOSBC", [])  # nothing stated, so nothing hidden
    assert rules.may_bid("SBA", ["8a"])
    assert not rules.may_bid("8A", ["small"])
    assert not rules.may_bid("SBA", ["large"])
    assert rules.may_bid("WOSB", ["edwosb"])
    assert rules.may_bid("", ["large"])


def test_contract_value_range(score):
    contract = make_contract(amount=2_000_000.0)
    assert score(contract).level == 3
    assert score(contract, min_value=5_000_000) is None
    assert score(contract, max_value=1_000_000) is None


def test_saved_matches_drive_lists_and_overview(con, load):
    load([make_notice("a", title="Help desk", naics="541512"), make_notice("b", title="Pump")])
    load([make_contract(end_date=later(60)[:10])], full_snapshot=False)
    with con:
        save(con, Profile(**IT))
    assert rules.refresh(con) == 2
    page = queries.list_notices(con, queries.NoticeFilter(fit=2), "fit")
    assert [i["id"] for i in page["items"]] == ["fake-a"]
    assert page["items"][0]["reasons"]["title"] == ["help desk"]
    everything = queries.list_notices(con, queries.NoticeFilter(), "deadline")
    assert everything["total"] == 2
    home = queries.overview(con, 2)
    assert (home["open"], home["recompetes"]["count"]) == (1, 1)
    assert queries.get_notice(con, "fake-a")["level"] == 3


def test_suggests_codes_seen_with_the_keywords(con, load):
    load([make_notice(str(i), title="Help desk", naics="541519") for i in range(6)])
    found = rules.preview(con, Profile(keywords=["help desk"]))
    assert found["suggested_naics"] == ["541519"]
    assert found["keywords"] == {"help desk": 6}


def test_a_broad_phrase_does_not_suggest_codes(con, load):
    codes = ["541512", "541611", "541330", "561210"] * 3
    load([make_notice(str(i), title="Project management", naics=c) for i, c in enumerate(codes)])
    assert rules.preview(con, Profile(keywords=["project management"]))["suggested_naics"] == []


@pytest.mark.parametrize(
    "values",
    [
        {"naics": ["999999"]},
        {"states": ["Texas"]},
        {"statuses": ["large", "small"]},
        {"min_value": 5, "max_value": 1},
    ],
)
def test_impossible_profiles_are_refused(values):
    with pytest.raises(ValidationError):
        Profile(keywords=["help desk"], **values)


@pytest.mark.parametrize(
    "title, states",
    [
        ("Recreation Area Janitorial Services, Townshend Lake, Townshend, VT", {"VT"}),
        ("Janitorial Services, Recruiting Centers, 5 Locations in Northern MA", {"MA"}),
        ("Snow Removal VA Oklahoma City health care", {"OK"}),
        ("Mowing at Charleston, West Virginia", {"WV"}),
        ("Roof repair in Cheyenne WY", {"WY"}),
        ("LAMPS, FILTERS, OR SIMILAR", set()),
        ("USS Ohio and Virginia class pump parts", set()),
        ("IT support for VA", set()),
        ("Tank inspection, Kansas City VAMC", set()),
        ("CONTROL ASSEMBLY, CO", set()),
    ],
)
def test_finds_states_named_in_titles(title, states):
    assert named_states(title) == states


def test_a_state_in_the_title_counts_when_the_place_is_blank(con, load):
    load(
        [
            make_notice("vt", title="Help desk, Rutland, VT", state=""),
            make_notice("co", title="Help desk, Denver, CO", state=""),
            make_notice("blank", title="Help desk", state=""),
        ]
    )
    found = rules.match_notices(con, Profile(keywords=["help desk"], states=["CO"]))
    assert {m.record_id for m in found} == {"fake-co", "fake-blank"}


def test_contracts_without_a_state_are_left_out_when_states_are_chosen(con, load):
    load([make_contract("us", state="CO"), make_contract("abroad", state="")])
    work = {"keywords": [make_contract("x").description]}
    assert len(rules.match_contracts(con, Profile(**work))) == 2
    found = rules.match_contracts(con, Profile(**work, states=["CO"]))
    assert [m.record_id for m in found] == ["fake-us"]


@pytest.mark.parametrize(
    "title, description, states",
    [
        ("Custodial Services for MO015", "", {"MO"}),
        ("Generator service", "Place of performance: Tinker AFB, OK 73145 USA", {"OK"}),
        ("Janitorial services, Camp Arifjan, Kuwait", "", {ABROAD}),
        ("Janitorial services", "Send questions to an office in Dayton, OH 45433.", set()),
        ("Elevator maintenance, Panama City, FL", "", {"FL"}),
    ],
)
def test_reads_the_place_of_work_from_the_text(title, description, states):
    assert stated_places(title, description) == states


def test_mentions_include_addresses():
    assert mentioned_states("Mail to Dayton, OH 45433 or Boise, Idaho.") == {"OH", "ID"}


def test_place_evidence_limits_how_well_a_notice_fits(con, load):
    def notice(key, title="Help desk", description="", **values):
        return make_notice(key, title=title, description=description, naics="541513", **values)

    load(
        [
            notice("here", state="OH", country="USA"),
            notice("said-here", description="Place of performance: Dayton, OH 45433"),
            notice("mentions-here", description="The office is in Dayton, Ohio."),
            notice("silent"),
            notice("mentions-other", description="The office is in Boise, Idaho."),
            notice("said-other", description="Place of performance: Boise, ID 83702"),
            notice("abroad", title="Help desk, Kuwait"),
        ]
    )
    work = {"keywords": ["help desk"], "naics": ["541513"]}
    local = rules.match_notices(con, Profile(**work, states=["OH"]))
    assert {m.record_id.removeprefix("fake-"): (m.level, m.place) for m in local} == {
        "here": (3, ""),
        "said-here": (3, ""),
        "mentions-here": (3, ""),
        "silent": (2, "unknown"),
        "mentions-other": (1, "ID"),
    }
    everywhere = rules.match_notices(con, Profile(**work))
    assert [m.level for m in everywhere] == [3] * 7


def test_other_names_for_the_same_work_count(con, load):
    load(
        [
            make_notice("same", title="Custodial services", naics="561720"),
            make_notice("both", title="Janitorial and custodial services", naics="561720"),
            make_notice("other", title="Dry cleaning services", naics="812320"),
        ]
    )
    profile = Profile(keywords=["janitorial services", "janitorial"], naics=["561720"])
    found = {m.record_id: m for m in rules.match_notices(con, profile)}
    assert set(found) == {"fake-same", "fake-both"}
    assert found["fake-same"].level == rules.STRONG
    assert found["fake-same"].title == ["custodial services", "custodial"]
    assert rules.preview(con, profile)["keywords"]["janitorial services"] >= 1


def test_leaving_words_out_stays_exact(con, load):
    load([make_notice("a", title="Custodial services", naics="561720")])
    assert rules.match_notices(con, Profile(naics=["561720"], exclude=["janitorial"]))


def test_a_profile_saved_during_matching_wins(path, load, con, monkeypatch):
    load([make_notice("a", title="Help desk"), make_notice("b", title="Roof repair")])
    with con:
        save(con, Profile(keywords=["help desk"]))
    real = rules.match_contracts

    def slow(con, profile):
        monkeypatch.setattr(rules, "match_contracts", real)
        other = db.connect(path)  # another window or program saves, and matches first
        with other:
            save(other, Profile(keywords=["roof repair"]))
        rules.refresh(other)
        other.close()
        return real(con, profile)

    monkeypatch.setattr(rules, "match_contracts", slow)
    assert rules.refresh(con) == 1
    assert [r["record_id"] for r in con.execute("SELECT record_id FROM matches")] == ["fake-b"]


@pytest.mark.parametrize(
    "term, expected",
    [
        ("security guard services", ["guard services", "security guard"]),
        ("armed security guards", ["armed guard services"]),
        ("security guard service", ["guard services", "security guard"]),
        ("trash removal", ["refuse removal", "garbage removal", "solid waste removal"]),
        ("Custodial", ["janitorial"]),
        ("welding", []),
    ],
)
def test_other_names_for_the_same_work(term, expected):
    assert synonyms.others(term) == expected


def test_awards_and_closed_notices_are_matched_too(con, load):
    load(
        [
            make_notice("open", title="Help desk"),
            make_notice("won", title="Help desk", kind="award"),
            make_notice("closed", title="Help desk", deadline=later(-1), deadline_utc=later(-1)),
            make_notice("unrelated", title="Pump", kind="award"),
        ]
    )
    with con:
        save(con, Profile(**IT))
    rules.refresh(con)

    def fits(stage):
        page = queries.list_notices(con, queries.NoticeFilter(stage=stage, fit=2), "fit")
        return {i["id"] for i in page["items"]}

    assert fits("award") == {"fake-won"}
    assert fits("live") == {"fake-open"}
    assert fits("all") == {"fake-open", "fake-won", "fake-closed"}
    # The form counts what can still be answered.
    assert rules.preview(con, Profile(**IT))["notices"]["good"] == 1


def test_phrase_counts_add_up_to_what_is_found(con, load):
    load([make_notice("a", title="Help desk"), make_notice("b", title="Help desk", kind="award")])
    ends = {"runs": later(60)[:10], "ended": later(-30)[:10]}
    load([make_contract(id, end_date=end) for id, end in ends.items()], full_snapshot=False)
    found = rules.preview(con, Profile(keywords=["help desk"]))
    assert (found["notices"]["good"], found["contracts"]["good"]) == (1, 1)
    assert found["keywords"] == {"help desk": 2}


@pytest.mark.parametrize(
    "code, status",
    [("8A", "8a"), ("8AN", "8a"), ("HZC", "hubzone"), ("HZS", "hubzone"), ("SDVOSBS", "sdvosb")],
)
def test_a_set_aside_is_open_only_to_its_kind_of_business(code, status):
    assert rules.may_bid(code, ["small", status])
    assert not rules.may_bid(code, ["small"])


def test_work_abroad_is_left_out_when_states_are_chosen(score):
    abroad = make_notice(title="Help desk", country="DEU")
    assert score(abroad)
    assert score(abroad, states=["TX"]) is None


def test_excluded_words_leave_contracts_out(score):
    assert score(make_contract())
    assert score(make_contract(), exclude=["support"]) is None
