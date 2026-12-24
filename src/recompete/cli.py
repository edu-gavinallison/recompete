"""The `recompete` command."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from recompete import __version__
from recompete.matching import links, rules
from recompete.sources import SOURCES, SourceError
from recompete.store import db


def _sync(path: Path, keys: list[str], everything: bool) -> int:
    db.initialise(path)
    failed = 0
    for key in keys or list(SOURCES):
        source, last = SOURCES[key], ""

        def show(message: str, _fraction: float | None) -> None:
            nonlocal last
            if message != last:
                last = message
                print(f"\r\033[K  {message}", end="", flush=True)

        print(source.label)
        try:
            r = db.sync(path, source, show, everything)
        except SourceError as err:
            failed += 1
            print(f"\r\033[K  Failed: {err}", file=sys.stderr)
            continue
        print(
            f"\r\033[K  {r.total:,} records checked: {r.added:,} new, "
            f"{r.changed:,} changed, {r.removed:,} no longer listed"
        )
    con = db.connect(path)
    rules.refresh(con)
    links.refresh(con)
    con.close()
    return 1 if failed else 0


def _serve(path: Path, port: int, open_browser: bool) -> int:
    import uvicorn

    from recompete.api.app import create_app

    app = create_app(path)
    address = f"http://localhost:{port}"
    print(f"Recompete is running at {address}\nData: {path}\nPress Ctrl+C to stop.")
    if open_browser:
        threading.Timer(1, webbrowser.open, [address]).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="recompete", description="Find government contracts before they come up for bid again."
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", type=Path, default=None, help="database file to use")
    parser.add_argument("--port", type=int, default=8484)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    commands = parser.add_subparsers(dest="command")
    sync = commands.add_parser("sync", help="update data without opening the app")
    sync.add_argument("source", nargs="*", choices=[*SOURCES, []], help="default: every source")
    sync.add_argument(
        "--full", action="store_true", help="download everything again, not only what changed"
    )
    args = parser.parse_args(argv)
    path = args.db or db.default_path()
    if args.command == "sync":
        return _sync(path, args.source, args.full)
    return _serve(path, args.port, not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
