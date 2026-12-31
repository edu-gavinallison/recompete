from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from conftest import make_contract, make_notice
from fastapi.testclient import TestClient

from recompete.ai import choosing, providers
from recompete.ai.providers import AIError, Model
from recompete.api.app import create_app
from recompete.matching.profile import Profile, load, save
from recompete.matching.rules import match_contracts, match_notices, preview
from recompete.matching.unused import unused

LOCAL = Model("ollama:test", "test", True, 24_000)
COMPANY = Profile(summary="We do archaeology.", keywords=["archaeology"], naics=["541720"])


@pytest.fixture
def records(load):
    def survey(n, who, text):
        return make_contract(n, incumbent=who, description=text, naics="541720")

    load(
        [
            survey("a1", "ONE", "CRI CLASS III, OREGON"),
            survey("a2", "TWO", "CRI NEAR BURNS"),
            survey("a3", "TWO", "ZEBRA COUNT"),
            survey("a4", "ONE", "ARCHAEOLOGY AT FORT HALL"),
            *(
                make_contract(f"b{n}", incumbent=f"M{n}", description="MOWING", naics="561730")
                for n in range(30)
            ),
            make_contract("c1", incumbent="M1", description="CRI CABLES", naics="335921"),
        ]
    )


def test_lists_words_that_more_than_one_company_uses(con, records):
    words = {w["word"]: w for w in unused(con, COMPANY)}
    assert words["cri"]["contracts"] == 2
    assert "CRI" in words["cri"]["example"]
    # Used by one company, in another industry, or only where a phrase already matches.
    assert not words.keys() & {"zebra", "mowing", "fort", "hall"}


def test_nothing_to_list_without_an_industry(con, records):
    assert unused(con, Profile(keywords=["archaeology"])) == []


def test_record_words_count_only_in_the_companys_industries(con, records):
    p = COMPANY.model_copy(update={"record_words": ["cri"]})
    levels = {m.record_id.removeprefix("fake-"): m for m in match_contracts(con, p)}
    assert levels["a1"].level == levels["a2"].level == 3
    assert levels["a1"].title == ["cri"]
    assert levels["a3"].level == 1
    assert "c1" not in levels
    assert preview(con, p)["record_words"] == {"cri": 2}


def test_record_words_work_the_same_way_for_notices(con, load):
    load(
        [
            make_notice("n1", title="CRI near Burns", naics="541720"),
            make_notice("n2", title="CRI cables", naics="335921"),
        ]
    )
    p = COMPANY.model_copy(update={"record_words": ["cri"]})
    assert [(m.record_id.removeprefix("fake-"), m.level) for m in match_notices(con, p)] == [
        ("n1", 3)
    ]


def test_a_profile_from_an_earlier_version_still_opens(con):
    with con:
        save(con, Profile(keywords=["mowing"]))
        con.execute("UPDATE profile SET data = json_remove(data, '$.record_words')")
    assert load(con)["record_words"] == []


def answers(monkeypatch, *words):
    asked = []

    def ask(model, system, prompt, schema):
        asked.append(prompt)
        return {
            "words": [w if not isinstance(w, str) else {"word": w, "means": "x"} for w in words]
        }

    monkeypatch.setattr(choosing, "ask", ask)
    return asked


WORDS = [
    {"word": "cri", "contracts": 2, "example": "CRI CLASS"},
    {"word": "archaeology", "contracts": 1, "example": ""},
    {"word": "class iii", "contracts": 1, "example": ""},
]


def test_keeps_only_listed_words_that_are_new(monkeypatch):
    asked = answers(monkeypatch, "CRI", "cri", "made up", "archaeology", None, {"word": 3})
    found = choosing.choose(LOCAL, COMPANY, WORDS)
    assert found == {"read": 3, "words": [{"word": "cri", "means": "x", "contracts": 2}]}
    assert "- cri  (as in: CRI CLASS)" in asked[0]


def test_sends_no_more_than_the_model_can_read(monkeypatch):
    asked = answers(monkeypatch)
    room = Model("ollama:tiny", "tiny", True, 120)
    assert choosing.choose(room, COMPANY, WORDS)["read"] < 3
    assert "class iii" not in asked[0]
    with pytest.raises(AIError, match="too long"):
        choosing.choose(Model("ollama:x", "x", True, 10), COMPANY, WORDS)


@pytest.mark.parametrize(
    "model, retries", [(providers.CLAUDE, True), (providers.CLAUDE_SMALL, False)]
)
def test_only_models_that_have_a_fallback_ask_for_one(monkeypatch, model, retries):
    import anthropic

    sent = {}
    message = SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{}")]
    )

    @contextmanager
    def stream(**values):
        sent.update(values)
        yield SimpleNamespace(get_final_message=lambda: message)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    monkeypatch.setattr("anthropic.Anthropic", lambda: client)
    providers.ask(model, "s", "p", {})
    assert (sent["fallbacks"] is not anthropic.omit) == retries
    assert (sent["betas"] is not anthropic.omit) == retries
    assert providers.find(model.id) == model


def test_over_the_api(path, records, monkeypatch):
    answers(monkeypatch, "cri")
    monkeypatch.setattr(providers, "find", lambda _: LOCAL)
    with TestClient(create_app(path, {}), base_url="http://localhost") as client:
        body = {"profile": COMPANY.model_dump(), "model": LOCAL.id}
        found = client.post("/api/profile/words", json=body).json()
        assert [w["word"] for w in found["words"]] == ["cri"]
        assert client.get("/api/profile").json() is None  # offering saves nothing
        body["profile"]["naics"] = []
        assert client.post("/api/profile/words", json=body).status_code == 422
