import pytest
from conftest import make_contract
from fastapi.testclient import TestClient

from recompete.api.app import create_app
from recompete.matching.asking import INSIDE, questions
from recompete.matching.profile import Profile

COMPANY = Profile(summary="We run help desks.", keywords=["help desk"], naics=["541513"])


@pytest.fixture
def records(load):
    def made(n, text, code, kind, holder, **values):
        return make_contract(
            n,
            description=text,
            naics=code,
            naics_label=f"INDUSTRY {code}",
            psc_label=kind,
            incumbent=holder,
            **{"end_date": "2099-01-01"} | values,
        )

    rows = [
        made("nurse", "REGISTERED NURSE EMERGENCY CLINIC STAFFING", "541513", "NURSING", "X"),
        made("vague", "SUPPORT SERVICES", "541513", "OTHER", "X"),
        made(
            "ended",
            "ORBITAL TELESCOPE MIRROR POLISHING",
            "541513",
            "SPACE",
            "X",
            end_date="2020-01-01",
        ),
        made("boats", "HARBOR PATROL BOAT ENGINE OVERHAUL", "336611", "SHIPS", "BOATS INC"),
    ]
    for holder in ("A", "B", "C"):
        for n in (1, 2):
            rows.append(made(f"{holder}{n}", "HELP DESK", "541513", "DESK", holder))
        rows.append(
            made(
                f"{holder}train",
                "CLASSROOM SOFTWARE TRAINING COURSES",
                "611420",
                "TRAINING",
                holder,
            )
        )
    load(rows)


def ids(found):
    return [q["id"].removeprefix("fake-") for q in found]


def test_asks_about_unsure_work_and_what_similar_companies_also_do(con, records):
    found = questions(con, COMPANY)
    assert ids(found)[0] == "nurse"
    assert ids(found)[1] in ("Atrain", "Btrain", "Ctrain") and len(found) == 2
    assert [q["outside"] for q in found] == [False, True]


def test_kinds_of_work_are_asked_about_once(con, records):
    nurse, training = questions(con, COMPANY)
    assert ids(questions(con, COMPANY, [nurse["work"]])) == ids([training])
    answered = COMPANY.model_copy(
        update={"wanted": [nurse["work"]], "unwanted": [training["work"]]}
    )
    assert questions(con, answered) == []


def test_a_round_is_short(con, load):
    load(
        [
            make_contract(
                str(n),
                description=f"KIND{'ABCDEFGHIJ'[n]} VALVE PUMP MOTOR GASKET",
                naics="541513",
                psc_label=f"KIND {n}",
                end_date="2099-01-01",
            )
            for n in range(10)
        ]
    )
    assert len(questions(con, COMPANY)) == INSIDE


def test_answers_are_saved(path, con, records):
    with TestClient(create_app(path, {}), base_url="http://localhost") as client:
        sent = {"profile": COMPANY.model_dump(), "asked": []}
        work = client.post("/api/profile/questions", json=sent).json()[0]["work"]
        body = COMPANY.model_dump() | {"wanted": [work]}
        assert client.put("/api/profile", json=body).json()["wanted"] == [work]
        assert client.get("/api/profile").json()["unwanted"] == []
        too_many = body | {"wanted": [f"work {n}" for n in range(41)]}
        assert client.put("/api/profile", json=too_many).status_code == 422
