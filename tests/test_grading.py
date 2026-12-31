import time
from types import SimpleNamespace

import pytest
from conftest import make_contract
from fastapi.testclient import TestClient

from recompete.ai import grading, providers
from recompete.ai.providers import AIError
from recompete.api import app as web
from recompete.matching import grades, rules
from recompete.matching.profile import Profile, save
from recompete.store import db, queries

COMPANY = Profile(summary="We do archaeology.", keywords=["survey"], naics=["541720"])


class Batches:
    """Stands in for Anthropic's batch service. Nothing is sent or paid for."""

    def __init__(self, answer):
        self.answer, self.sent, self.ready = answer, [], True

    def create(self, requests):
        self.sent.append(requests)
        return SimpleNamespace(id="b1")

    def retrieve(self, _):
        return SimpleNamespace(processing_status="ended" if self.ready else "in_progress")

    def results(self, _):
        for r in self.sent[-1]:
            message = SimpleNamespace(content=[SimpleNamespace(type="text", text=self.answer)])
            result = SimpleNamespace(type="succeeded", message=message)
            yield SimpleNamespace(custom_id=r["custom_id"], result=result)


@pytest.fixture
def claude(monkeypatch):
    batches = Batches("1. 20\n2 95\n3: 60\n9 99\n4 400\nThanks")
    client = SimpleNamespace(messages=SimpleNamespace(batches=batches))
    monkeypatch.setattr("anthropic.Anthropic", lambda: client)
    return batches


@pytest.fixture
def records(con, load):
    def dig(n, text, **values):
        return make_contract(n, description=text, naics="541720", end_date="2099-01-01", **values)

    load(
        [
            dig("a", "ROAD SURVEY"),
            dig("b", "CRI CLASS III"),
            dig("c", "POTTERY"),
            dig("d", "POTTERY", incumbent="SOMEONE ELSE"),
            dig("e", "BONES"),
            make_contract("old", description="SURVEY", naics="541720", end_date="2020-01-01"),
        ]
    )
    with con:
        save(con, COMPANY)
    rules.refresh(con)


def listed(con):
    found = queries.list_contracts(con, queries.ContractFilter(fit=1), "fit")["items"]
    return [(r["id"].removeprefix("fake-"), r["level"], r["grade"]) for r in found]


def by_text(con):
    """The grade each description got."""
    sql = "SELECT description, grade FROM matches JOIN contracts ON id = record_id"
    return dict(con.execute(sql).fetchall())


def test_grades_decide_the_level_and_the_order(con, records, claude):
    before = listed(con)
    assert before[0][0] in ("a", "old") and {g for *_, g in before} == {None}
    assert len(grading.waiting(con, COMPANY)) == 4  # the same work once, and nothing that ended
    grading.start(con)
    asked = claude.sent[0][0]["params"]["messages"][0]["content"]
    assert "We do archaeology." in asked and "SOMEONE ELSE" not in asked
    assert asked.count("POTTERY") == 1
    assert grading.finish(con)
    lines = [x.split(". ", 1)[1].split(" |")[0] for x in asked.split("\n") if x[:1].isdigit()]
    got = by_text(con)
    assert [got[t] for t in lines] == [20, 95, 60, None]
    graded = [r for r in listed(con) if r[2] is not None]
    assert [g for *_, g in graded] == sorted((g for *_, g in graded), reverse=True)
    assert all(level == grades.level(g) for _, level, g in graded)
    state = grading.state(con, True)
    assert state["waiting"] == 1 and state["problem"].startswith("1 contracts")


def test_grades_are_kept_but_not_for_another_description(con, records, claude):
    grading.start(con)
    grading.finish(con)
    rules.refresh(con)
    assert any(g for *_, g in listed(con))
    with con:
        save(con, COMPANY.model_copy(update={"summary": "We sell boats."}))
    rules.refresh(con)
    assert not any(g for *_, g in listed(con))
    with con:
        save(con, COMPANY)
    rules.refresh(con)
    assert any(g for *_, g in listed(con))


def test_never_sends_twice(con, records, claude):
    grading.start(con)
    with pytest.raises(AIError, match="already"):
        grading.start(con)
    claude.ready = False
    assert not grading.finish(con)
    assert len(claude.sent) == 1


def test_needs_a_description_of_the_company(con, records, claude):
    with con:
        save(con, Profile(keywords=["survey"]))
    with pytest.raises(AIError, match="what your company does"):
        grading.start(con)
    assert not claude.sent


def test_an_older_database_gets_the_new_column(path, con):
    con.execute("ALTER TABLE matches DROP COLUMN grade")
    con.commit()
    db.initialise(path)
    assert "grade" in {r["name"] for r in con.execute("PRAGMA table_info(matches)")}


def test_over_the_api(path, con, records, claude, monkeypatch):
    monkeypatch.setattr(providers, "claude_ready", lambda: True)
    monkeypatch.setattr(web, "GRADES_EVERY", 0.01)
    with TestClient(web.create_app(path, {}), base_url="http://localhost") as client:
        first = client.get("/api/grading").json()
        assert (first["waiting"], first["graded"], first["running"]) == (4, 0, False)
        assert 0 <= first["cents"] < 1 and not claude.sent  # looking costs nothing
        assert client.post("/api/grading").status_code == 202
        for _ in range(200):
            if not (now := client.get("/api/grading").json())["running"]:
                break
            time.sleep(0.01)
        assert now["graded"] >= 3
        row = client.get("/api/contracts", params={"fit": 3, "sort": "fit"}).json()["items"][0]
        assert row["grade"] == 95


def test_stops_waiting_for_grades_that_never_come(path, con, records, claude, monkeypatch):
    def refuse(_):
        raise AIError("Claude didn't accept your sign-in or key.")

    grading.start(con)
    monkeypatch.setattr(grading, "finish", refuse)
    grader = web.Grader(path)
    assert not grader._finished(con)
    con.execute("UPDATE grading SET started = '2026-01-01T00:00:00Z'")
    assert grader._finished(con)
    state = grading.state(con, True)
    assert not state["running"] and "never arrived" in state["problem"]


def test_says_done_only_once_the_new_order_is_in(con, records, claude, monkeypatch):
    grading.start(con)
    seen, refresh = [], rules.refresh

    def watched(con):
        seen.append(grading.running(con))
        return refresh(con)

    monkeypatch.setattr(rules, "refresh", watched)
    grading.finish(con)
    assert seen == [True] and not grading.running(con)


def test_collects_grades_asked_for_just_as_it_stops_waiting(
    path, con, records, claude, monkeypatch
):
    looks, finish = [], grading.finish

    def click_after_first(con):
        looks.append(1)
        done = finish(con)
        if len(looks) == 1:
            grading.start(con)
        return done

    monkeypatch.setattr(grading, "finish", click_after_first)
    web.Grader(path)._run()
    assert len(looks) == 2 and not grading.running(con)


def test_reads_answers_in_other_shapes():
    keys = ["a", "b", "c"]
    said = "Let me grade.\n\n1 ROOF 2026: not its work, 12.\n2 DIG 45: core. Fits 88\n3 LAB: 40"
    assert grading.read(said, keys) == {"a": 12, "b": 88, "c": 40}
    assert grading.read("5\n90\n33", keys) == {"a": 5, "b": 90, "c": 33}
    # One too many, so nobody can tell which grade belongs to which contract.
    assert grading.read("5\n90\n33\n7", keys) == {}
    assert grading.read("1 ROOF REPAIR FY 26\n2 no idea\n3 LAB 40", keys) == {}


def test_examples_are_sent_and_change_the_grades_that_count(con, records, claude):
    grading.start(con)
    grading.finish(con)
    assert any(g for *_, g in listed(con))
    asked = claude.sent[0][0]["params"]["messages"][0]["content"]
    assert "would_bid" not in asked and "would_not_bid" not in asked
    with con:
        save(con, COMPANY.model_copy(update={"wanted": ["KIVA MAPPING"], "unwanted": ["PAVING"]}))
    rules.refresh(con)
    assert not any(g for *_, g in listed(con))
    grading.start(con)
    asked = claude.sent[1][0]["params"]["messages"][0]["content"]
    assert asked.index("<would_bid>") < asked.index("- KIVA MAPPING") < asked.index("</would_bid>")
    assert asked.index("<would_not_bid>") < asked.index("- PAVING") < asked.index("<contracts>")
