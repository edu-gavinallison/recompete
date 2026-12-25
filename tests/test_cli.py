import socket

import pytest

from recompete import cli
from recompete.sources import SOURCES


@pytest.fixture
def opened(monkeypatch):
    """The pages opened in a browser. The app itself must not start."""
    monkeypatch.setattr("uvicorn.Server.run", lambda *_, **__: pytest.fail("the app started"))
    pages = []
    monkeypatch.setattr(cli.webbrowser, "open", pages.append)
    return pages


def test_a_port_in_use_is_explained_before_anything_starts(tmp_path, capsys, opened):
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        file = tmp_path / "a.db"
        assert cli.main(["--port", str(port), "--db", str(file)]) == 1
    said = capsys.readouterr()
    assert "running at" not in said.out
    assert f"Port {port} is already in use" in said.err
    assert f"--port {port + 1}" in said.err
    assert not file.exists()
    assert not opened


@pytest.mark.parametrize("family, host", [(socket.AF_INET, ""), (socket.AF_INET6, "::1")])
def test_a_program_a_browser_would_open_instead_is_noticed(family, host, capsys):
    try:
        other = socket.socket(family)
        other.bind((host, 0))
    except OSError:
        pytest.skip("this computer has no IPv6")
    with other:
        other.listen()
        assert cli._claim(other.getsockname()[1]) is None
    assert "already in use" in capsys.readouterr().err


def test_an_impossible_port_is_explained(tmp_path, capsys, opened):
    assert cli.main(["--port", "99999", "--db", str(tmp_path / "a.db")]) == 1
    assert "Port 99999 can't be used" in capsys.readouterr().err


def test_only_this_computer_can_reach_the_app():
    claimed = cli._claim(0)
    with claimed:
        assert claimed.getsockname()[0] == "127.0.0.1"


def test_sync_passes_on_its_options(tmp_path, monkeypatch, capsys):
    asked = []

    def sync(path, source, _progress, everything):
        asked.append((path, source.key, everything))
        return cli.db.Result()

    monkeypatch.setattr(cli.db, "sync", sync)
    file = tmp_path / "other.db"
    assert cli.main(["--db", str(file), "sync", "sam", "--full"]) == 0
    assert asked == [(file, "sam", True)]
    asked.clear()
    assert cli.main(["--db", str(file), "sync"]) == 0
    assert asked == [(file, key, False) for key in SOURCES]
