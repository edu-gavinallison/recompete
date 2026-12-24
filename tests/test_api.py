import time

import pytest
from conftest import FakeSource, make_notice
from fastapi.testclient import TestClient

from recompete.api.app import create_app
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
