import asyncio
import sqlite3
import threading
import time
from pathlib import Path

import pytest
from conftest import FakeSource, make_notice
from fastapi.testclient import TestClient

from recompete.ai import drafting, providers
from recompete.api import app as app_module
from recompete.api.app import create_app
from recompete.matching import rules
from recompete.sources import SourceError


@pytest.fixture
def client(path):
    sources = {"fake": FakeSource([make_notice("a")])}
    with TestClient(create_app(path, sources), base_url="http://localhost") as c:
        yield c


def finish(client):
    for _ in range(200):
        [source] = client.get("/api/status").json()["sources"]
        if source["last_run"] and source["last_run"]["status"] != "running":
            return source
        time.sleep(0.02)
    raise AssertionError("sync never finished")


def test_sync_then_browse(client):
    assert client.get("/api/notices").json()["total"] == 0
    assert client.post("/api/sync/fake").status_code == 202
    assert finish(client)["last_run"]["added"] == 1
    [item] = client.get("/api/notices", params={"q": "network"}).json()["items"]
    detail = client.get(f"/api/notices/{item['id']}").json()
    assert detail["title"] == "Network support services"
    assert client.get("/api/contracts").json()["total"] == 0
    assert client.get("/api/contracts/timeline").json() == []


def test_failure_reaches_the_status_page(path):
    sources = {"fake": FakeSource([make_notice("a")], error=SourceError("Site is down"))}
    with TestClient(create_app(path, sources), base_url="http://localhost") as c:
        c.post("/api/sync/fake")
        assert finish(c)["last_run"]["message"] == "Site is down"


def test_unknown_things(client):
    assert client.get("/api/notices/nope").status_code == 404
    assert client.post("/api/sync/nope").status_code == 404
    assert client.get("/api/nope").status_code == 404
    assert client.get("/api/notices", params={"sort": "rowid; DROP"}).status_code == 422


def test_other_sites_are_refused(client):
    headers = {"sec-fetch-site": "cross-site"}
    assert client.post("/api/sync/fake", headers=headers).status_code == 403
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400


def test_saving_a_profile_scores_what_is_already_here(client):
    client.post("/api/sync/fake")
    finish(client)
    assert client.get("/api/profile").json() is None
    draft = {"name": "Harbor", "keywords": ["network support"], "naics": ["541512"]}
    assert client.post("/api/profile/preview", json=draft).json()["notices"]["good"] == 1
    assert client.get("/api/profile").json() is None  # a preview saves nothing
    assert client.put("/api/profile", json=draft).json()["name"] == "Harbor"
    [match] = client.get("/api/notices?fit=2&sort=fit").json()["items"]
    assert match["reasons"]["title"] == ["network support"]
    assert client.get("/api/overview").json()["open"] == 1


@pytest.mark.parametrize(
    "body, message",
    [
        ({"name": "Empty"}, "Add at least one keyword or industry code."),
        ({"naics": ["999999"]}, "999999 isn't a known industry code."),
    ],
)
def test_profile_problems_are_explained(client, body, message):
    answer = client.put("/api/profile", json=body)
    assert (answer.status_code, answer.json()["detail"]) == (422, message)


def test_unreadable_documents_are_explained(client):
    answer = client.post("/api/profile/read-document?name=a.pdf", content=b"not a pdf")
    assert answer.status_code == 422
    assert "PDF" in answer.json()["detail"]


def test_a_sync_matches_new_records_to_the_profile(client):
    client.put("/api/profile", json={"keywords": ["network support"]})
    client.post("/api/sync/fake")
    finish(client)
    for _ in range(200):
        if client.get("/api/notices?fit=2").json()["total"]:
            return
        time.sleep(0.02)
    raise AssertionError("the new notice was never matched")


def test_local_drafts_take_industry_codes_from_real_records(client, monkeypatch):
    model = providers.Model("ollama:tiny", "tiny", True, 1000)
    drafted = {"profile": {"keywords": ["network support"], "naics": ["111110"]}}
    monkeypatch.setattr(providers, "find", lambda _: model)
    monkeypatch.setattr(drafting, "draft", lambda *_: drafted)
    monkeypatch.setattr(rules, "preview", lambda *_: {"suggested_naics": ["541512"]})
    body = {"text": "x" * 300, "model": "ollama:tiny"}
    answer = client.post("/api/profile/draft", json=body).json()
    assert answer["profile"]["naics"] == ["541512"]
    assert answer["codes_from_records"]


def test_starting_again_updates_the_matches(path, con, load):
    from recompete.matching.profile import Profile, save

    load([make_notice("a")])
    with con:
        save(con, Profile(keywords=["network support"]))
    with TestClient(create_app(path, {}), base_url="http://localhost") as c:
        assert c.get("/api/notices", params={"fit": 2}).json()["total"] == 1


def test_a_failed_first_download_still_matches_what_arrived(path):
    error = SourceError("Site is down")
    sources = {"fake": FakeSource([make_notice(str(i)) for i in range(1000)], error=error)}
    with TestClient(create_app(path, sources), base_url="http://localhost") as c:
        c.put("/api/profile", json={"keywords": ["network support"]})
        c.post("/api/sync/fake")
        finish(c)
        for _ in range(200):
            if c.get("/api/notices?fit=2").json()["total"] == 1000:
                return
            time.sleep(0.02)
    raise AssertionError("what arrived was never matched")


def test_a_first_download_is_matched_as_it_arrives(path, monkeypatch):
    from recompete.api import app as api

    monkeypatch.setattr(api, "MATCH_EVERY", 0)
    seen = []

    class Slow(FakeSource):
        def fetch(self, progress):
            yield from self.records
            progress("Halfway", 0.5)
            seen.append(c.get("/api/notices?fit=2").json()["total"])

    with TestClient(
        create_app(path, {"fake": Slow([make_notice(str(i)) for i in range(1000)])}),
        base_url="http://localhost",
    ) as c:
        c.put("/api/profile", json={"keywords": ["network support"]})
        c.post("/api/sync/fake")
        finish(c)
    assert seen == [1000]


def test_a_save_never_undoes_one_made_in_another_window(client):
    first = client.put("/api/profile", json={"keywords": ["help desk"]}).json()
    second = client.put("/api/profile", json=first | {"keywords": ["roof repair"]})
    assert second.status_code == 200
    for stale in (first, first | {"updated": None}):
        answer = client.put("/api/profile", json=stale | {"keywords": ["mowing"]})
        assert answer.status_code == 409
        assert "another window" in answer.json()["detail"]
    assert client.get("/api/profile").json()["keywords"] == ["roof repair"]


def test_files_over_the_limit_are_refused(client, monkeypatch):
    from recompete.ai import reading

    monkeypatch.setattr(reading, "MAX_BYTES", 1000)
    monkeypatch.setattr(reading, "read_document", lambda *_: pytest.fail("it was read"))
    answer = client.post("/api/profile/read-document?name=a.txt", content=b"x" * 1001)
    assert (answer.status_code, answer.json()["detail"]) == (413, "Use a file under 15 MB.")


@pytest.mark.parametrize("address", ["http://[", "http://a b:c", "ftp://example.com", "http://"])
def test_broken_addresses_are_explained(client, address):
    answer = client.post("/api/profile/read-website", json={"address": address})
    assert answer.status_code == 422
    assert "Enter a web address" in answer.json()["detail"]


def test_counting_stops_when_nobody_waits_for_it(path, monkeypatch):
    """The form drops a count when it changes, and a pile of dropped counts held up saving."""
    outcome = []

    def count_for_long(con, _profile):
        try:
            con.execute(
                "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 30000000)"
                "SELECT max(i) FROM n"
            ).fetchone()
            outcome.append("finished")
        except sqlite3.OperationalError:
            outcome.append("stopped")
            raise

    monkeypatch.setattr(rules, "preview", count_for_long)
    app = create_app(path)
    body = b'{"keywords": ["help desk"]}'
    messages = [{"type": "http.request", "body": body}, {"type": "http.disconnect"}]
    scope = {
        "type": "http", "method": "POST", "path": "/api/profile/preview", "query_string": b"",
        "headers": [(b"host", b"localhost"), (b"content-type", b"application/json")],
    }  # fmt: skip

    async def leave():
        async def receive():
            if len(messages) == 1:
                await asyncio.sleep(0.2)
            return messages.pop(0) if messages else await asyncio.Event().wait()

        async def send(_):
            pass

        await app(scope, receive, send)

    asyncio.run(leave())
    assert outcome == ["stopped"]


def test_a_sync_makes_the_links_again(client, path, monkeypatch):
    for thread in threading.enumerate():
        if thread.name == "links":
            thread.join()  # the app makes them when it starts, too
    made = []  # by database, since a sync from an earlier test may still be busy

    def refresh(con):
        made.append(Path(con.execute("PRAGMA database_list").fetchone()["file"]).resolve())

    monkeypatch.setattr(app_module.links, "refresh", refresh)
    client.post("/api/sync/fake")
    finish(client)
    for _ in range(200):  # the links come after the download is done
        if client.get("/api/status").json()["sources"][0]["progress"] is None:
            break
        time.sleep(0.02)
    assert made.count(path.resolve()) == 1


def test_another_program_on_this_computer_cannot_write(client):
    """Another port on localhost counts as the same site."""
    headers = {"sec-fetch-site": "same-site"}
    assert client.post("/api/sync/fake", headers=headers).status_code == 403


def test_the_app_knows_when_there_is_no_data_yet(client):
    assert client.get("/api/status").json()["has_data"] is False
    client.post("/api/sync/fake")
    finish(client)
    assert client.get("/api/status").json()["has_data"] is True
