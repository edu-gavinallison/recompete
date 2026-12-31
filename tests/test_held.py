import pytest
from conftest import make_contract
from fastapi.testclient import TestClient

from recompete.api.app import create_app
from recompete.matching import held


@pytest.fixture
def records(load):
    """Two surveyors, and enough other work for a phrase to stand out."""
    load(
        [
            make_contract("a1", incumbent="PALEO, LLC", description="CULTURAL INVENTORY, OREGON"),
            make_contract("a2", incumbent="PALEO, LLC", description="FIRE CULTURAL INVENTORY 2026"),
            make_contract("a3", incumbent="PALEO, LLC", description="PALEO ZZQ SURVEYING"),
            *(
                make_contract(f"b{n}", incumbent="OTHER INC", description="CULTURAL INVENTORY")
                for n in range(5)
            ),
            *(
                make_contract(f"c{n}", incumbent="MOWERS", description="MOWING", naics="561730")
                for n in range(60)
            ),
            *(
                make_contract(f"d{n}", incumbent="MOWERS", description="OREGON", naics="561730")
                for n in range(6)
            ),
        ]
    )


@pytest.mark.parametrize(
    "name, same",
    [
        ("West 4th Strategy, LLC", "west 4th strategy"),
        ("The Beacon Group, L.L.C.", "beacon group"),
        ("O'Neil Co., Inc.", "oneil"),
    ],
)
def test_names_ignore_punctuation_and_endings(name, same):
    assert held.plain(name) == same


def test_holders_match_whole_words_and_put_the_same_name_first(con, load):
    names = ["ACME SERVICES LLC", "ACME, INC.", "ACMES LLC", "BIG ACME"]
    load([make_contract(str(n), incumbent=name) for n, name in enumerate(names)])
    assert [h["name"] for h in held.holders(con, "Acme")] == ["ACME, INC.", "ACME SERVICES LLC"]
    assert held.holders(con, "") == held.holders(con, "LLC") == []


def test_suggests_words_for_the_work(con, records):
    found = held.suggest(con, ["PALEO, LLC"])
    assert found["contracts"] == 3
    phrases = {s["phrase"]: (s["yours"], s["all"]) for s in found["phrases"]}
    # A phrase that contains another suggestion would find nothing more.
    assert phrases.keys() & {"cultural", "inventory", "cultural inventory"}
    assert "fire cultural inventory" not in phrases
    assert set(phrases.values()) == {(2, 7)}
    # Not a place, the company's own name, or a term nobody else uses.
    assert not phrases.keys() & {"oregon", "paleo", "zzq", "surveying"}
    assert found["naics"] == [{"code": "541512", "yours": 3}]


def test_phrases_already_chosen_are_not_suggested(con, records):
    known = ["cultural", "inventory"]
    assert held.suggest(con, ["PALEO, LLC"], known)["phrases"] == []


def test_a_company_without_contracts_gets_nothing(con, records):
    assert held.suggest(con, ["NOBODY"]) == {
        "contracts": 0,
        "phrases": [],
        "naics": [],
        "examples": [],
    }


def test_over_the_api(path, records):
    with TestClient(create_app(path, {}), base_url="http://localhost") as client:
        found = client.get("/api/holders", params={"name": "paleo"}).json()
        assert found == [{"name": "PALEO, LLC", "contracts": 3}]
        body = {"names": ["PALEO, LLC"], "keywords": []}
        assert client.post("/api/profile/from-contracts", json=body).json()["phrases"]
        assert client.get("/api/profile").json() is None  # suggesting saves nothing
        assert client.post("/api/profile/from-contracts", json={"names": []}).status_code == 422


def test_examples_are_the_newest_without_repeats(con, load):
    def won(n, text, start):
        return make_contract(n, description=text, incumbent="HARBOR LLC", start_date=start)

    load(
        [
            won("a", "MUSEUM ROOF REPAIR PHASE ONE", "2024-01-01"),
            won("b", "MUSEUM ROOF REPAIR PHASE TWO", "2025-01-01"),
            won("c", "NURSE STAFFING", "2023-01-01"),
        ]
    )
    examples = held.suggest(con, ["HARBOR LLC"])["examples"]
    assert [e.split(" | ")[0] for e in examples] == [
        "MUSEUM ROOF REPAIR PHASE TWO",
        "NURSE STAFFING",
    ]
    assert not any("HARBOR" in e for e in examples)
