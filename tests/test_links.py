import json
from datetime import date, timedelta

import pytest
from conftest import make_contract, make_notice
from fastapi.testclient import TestClient

from recompete.api.app import create_app
from recompete.matching import links
from recompete.matching.places import named_states
from recompete.store import queries

TITLE = "Elevator Maintenance Services, Hines Laundry Annex"


def day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def notice(native_id="n1", **values):
    defaults = {
        "title": TITLE,
        "posted": day(-5) + " 09:00:00",
        "solicitation": "36C25227Q0100",
        "agency": "VETERANS AFFAIRS, DEPARTMENT OF",
        "naics": "238290",
        "psc": "J035",
        "state": "IL",
    }
    return make_notice(native_id, **(defaults | values))


def contract(native_id="c1", **values):
    defaults = {
        "award_id": "36C25222C0044",
        "description": "ELEVATOR MAINTENANCE HINES LAUNDRY ANNEX",
        "incumbent": "OTIS ELEVATOR COMPANY",
        "agency": "Department of Veterans Affairs",
        "naics": "238290",
        "psc": "J035",
        "state": "IL",
        "start_date": day(-1500),
        "end_date": day(60),
    }
    return make_contract(native_id, **(defaults | values))


@pytest.fixture
def found(load, con):
    def run(*records) -> list[dict]:
        others = [
            contract(
                f"x{i}",
                award_id=f"{100000 + i}22C0001",
                description=f"ELEVATOR MAINTENANCE LAUNDRY ANNEX SITE{i}",
                agency="Other",
            )
            for i in range(6)
        ]
        load([*others, *[r for r in records if hasattr(r, "incumbent")]], full_snapshot=False)
        load([r for r in records if not hasattr(r, "incumbent")])
        links.refresh(con)
        return [dict(r) for r in con.execute("SELECT * FROM links")]

    return run


def test_same_office_work_and_words_is_likely(found, con):
    [link] = found(notice(), contract())
    assert link["kind"] == "likely"
    detail = queries.get_contract(con, link["contract_id"])
    [linked] = detail["notices"]
    assert linked["title"] == TITLE
    assert linked["reasons"]["office"] is True
    assert linked["reasons"]["place"] == "IL"
    assert "hines" in linked["reasons"]["words"]
    [back] = queries.get_notice(con, link["notice_id"])["contracts"]
    assert back["incumbent"] == "OTIS ELEVATOR COMPANY"


@pytest.mark.parametrize(
    "change",
    [
        {"psc": "S201", "naics": "561720"},
        {"end_date": day(700)},
        {"start_date": day(-10)},
        {"description": "BOILER INSPECTION"},
        {"award_id": "36C99922C0044", "description": "ELEVATOR MAINTENANCE"},
        {"description": "ELEVATOR MAINTENANCE HINES LAUNDRY ANNEX USS HALSEY"},
    ],
    ids=["other work", "ends too late", "just began", "words", "office", "ship"],
)
def test_conflicts_stop_a_likely_link(found, change):
    assert found(notice(), contract(**change)) == []


def test_a_state_in_the_title_has_to_agree(found):
    """The place field alone can be the office's, so equal wording outweighs it."""
    assert found(notice(title=TITLE + ", IL"), contract(state="OH")) == []


def test_equal_wording_outweighs_the_place_field(found):
    [link] = found(notice(), contract(state="OH"))
    assert '"apart": "IL and OH"' in link["reasons"]


@pytest.mark.parametrize(
    "notice_title, description, state, same",
    [
        ("Vehicle lease, Saudi", "VEHICLE LEASE, ISRAEL", "", False),
        ("Vehicle lease, Saudi", "VEHICLE LEASE, SAUDI ARABIA", "", True),
        ("Vehicle lease, Japan", "VEHICLE LEASE", "IL", False),
        ("Vehicle lease, Illinois", "VEHICLE LEASE, JAPAN", "", False),
        ("Vehicle lease, Japan", "VEHICLE LEASE", "", True),
        ("Vehicle lease", "VEHICLE LEASE", "IL", True),
    ],
)
def test_countries_have_to_agree(notice_title, description, state, same):
    states = named_states(notice_title)
    assert links.same_country(notice_title, description, states, state) is same


def test_work_in_another_country_is_not_linked(found):
    words = "Elevator Maintenance Hines Laundry Annex Boiler Plumbing Chiller Kitchen"
    theirs = contract(description=words + " ISRAEL", state="")
    assert len(found(notice(title=words, state=""), theirs)) == 1
    assert found(notice(title=words + " Japan", state=""), theirs) == []


def test_another_office_needs_nearly_all_the_words(found):
    [link] = found(notice(), contract(award_id="36C99922C0044"))
    assert '"office": false' in link["reasons"]


def test_construction_is_never_likely(found):
    assert found(notice(psc="Z2AA"), contract(psc="Z2AA")) == []


def test_a_number_in_the_text_is_named(found):
    text = "This is a follow-on to contract 36C252-22-C-0044."
    [link] = found(
        notice(title="Vertical transport", description=text, psc="", naics="", state=""), contract()
    )
    assert link["kind"] == "named"


def test_a_number_shared_by_two_contracts_is_not_trusted(found):
    text = "Follow-on to 36C25222C0044."
    twins = contract("a", description="ONE"), contract("b", description="TWO")
    assert found(notice(title="Vertical transport", description=text), *twins) == []


def test_the_award_a_notice_led_to_is_not_its_predecessor(found):
    text = "Awarded as 36C25222C0044."
    just_begun = contract(start_date=day(-10), description="LIFTS")
    assert found(notice(title="Vertical transport", description=text), just_begun) == []


def test_numbered_groups_have_to_agree():
    assert not links.same_labels("Janitorial Group 7", "JANITORIAL SERVICES GROUP 4")
    assert not links.same_labels("Support for PMA-201", "PMA 299 SUPPORT")
    assert links.same_labels("FY 27 Janitorial Group 7", "FY 24 JANITORIAL GROUP 7")


def test_agency_names_agree_across_sources():
    assert links.department("DEPT OF DEFENSE") == links.department("Department of Defense")


def test_only_a_notice_you_can_still_answer_counts(found, con, path):
    found(notice(), contract())
    f = queries.ContractFilter(replacement=True)
    [row] = queries.list_contracts(con, f, "ending")["items"]
    assert row["replacement_out"] == 1
    with con:
        con.execute("UPDATE notices SET deadline_utc = '2020-01-01T00:00:00Z'")
    assert queries.list_contracts(con, f, "ending")["total"] == 0
    assert len(queries.get_contract(con, row["id"])["notices"]) == 1
    with TestClient(create_app(path), base_url="http://localhost") as client:
        assert client.get("/api/contracts?replacement=true").json()["total"] == 0


def test_links_from_an_earlier_version_are_made_again(found, con, path):
    [made] = found(notice(), contract())
    row = (made["notice_id"], made["contract_id"])
    for version, old in ((0, []), (1, [("fake-n1", "fake-x0")])):  # none yet, and a wrong one
        with con:
            con.execute("DELETE FROM links")
            con.executemany("INSERT INTO links VALUES (?, ?, 'likely', 1, '{}')", old)
            con.execute(f"PRAGMA user_version = {version}")
        links.fill(path)
        assert [tuple(r) for r in con.execute("SELECT notice_id, contract_id FROM links")] == [row]


def test_the_name_of_a_site_is_no_sign_of_the_same_work(found):
    """The company that runs a site is named in most of its notices, so that proves little."""
    site = "Iowa Army Ammunition Plant"
    # Five other offices use these words too, so they look like words for a type of work.
    elsewhere = [
        contract(f"o{i}", award_id=f"{200000 + i}22C0001", description="IOWA PLANT UPGRADES")
        for i in range(5)
    ]
    asked = notice(
        title=f"Fiber Optic Upgrades at {site}",
        description="Send questions to Otis Elevator Company, which runs the plant.",
        state="IA",
    )
    rails = contract(description=f"C YARD RAILS UPGRADES AT {site.upper()}", state="IA")
    assert found(asked, rails, *elsewhere) == []
    fiber = contract(description=f"FIBER OPTIC CABLE AT {site.upper()}", state="IA")
    more = [
        contract(f"f{i}", award_id=f"{300000 + i}22C0001", description="FIBER OPTIC CABLE")
        for i in range(5)
    ]
    assert [link["contract_id"] for link in found(asked, fiber, *more)] == ["fake-c1"]


def test_a_contract_named_in_a_notice_is_linked_whatever_the_work(found):
    """Building work is never guessed at, but a number in the text is no guess."""
    text = "This replaces contract 36C25222C0044."
    [link] = found(notice(psc="Z2AA", description=text), contract(psc="Z2AA"))
    assert link["kind"] == "named"


def test_a_standing_invitation_is_not_a_replacement(found):
    text = "Otis Elevator Company holds one of these."  # so a rough match would be enough
    assert found(notice(title=f"BAA, {TITLE}", description=text), contract()) == []


def test_half_alike_is_enough_only_when_the_holder_is_named(found):
    vague = {"title": "Elevator Maintenance, Hines Laundry Kitchen"}
    assert found(notice(**vague), contract()) == []
    named = notice(**vague, description="The work is now done by Otis Elevator Company.")
    [link] = found(named, contract())
    assert json.loads(link["reasons"])["holder"] is True


def test_a_notice_for_one_numbered_part_needs_that_part(found):
    part = notice(title=f"{TITLE}, 6110-01-660-8072")
    assert found(part, contract()) == []
    same = contract(description="ELEVATOR MAINTENANCE HINES LAUNDRY ANNEX 6110016608072")
    assert len(found(part, same)) == 1
