"""The local web server: a JSON API plus the built web app."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Iterator
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from recompete import __version__
from recompete.sources import SOURCES, Source, SourceError
from recompete.store import db, queries

log = logging.getLogger("recompete")

Many = Annotated[list[str], Query(default_factory=list, max_length=60)]
Page = Annotated[int, Query(ge=1, le=10_000)]
Days = Annotated[int | None, Query(ge=0, le=3650)]


class SyncManager:
    """Runs one sync per source at a time, in the background."""

    def __init__(self, path: Path, sources: dict[str, Source]):
        self.path, self.sources = path, sources
        self._lock = threading.Lock()
        self.running: dict[str, dict] = {}

    def start(self, key: str) -> bool:
        with self._lock:
            if key in self.running:
                return False
            self.running[key] = {"message": "Starting", "fraction": None}
        threading.Thread(target=self._run, args=(key,), name=f"sync-{key}", daemon=True).start()
        return True

    def _run(self, key: str) -> None:
        def progress(message: str, fraction: float | None) -> None:
            self.running[key] = {"message": message, "fraction": fraction}

        try:
            db.sync(self.path, self.sources[key], progress)
        except SourceError as err:
            log.warning("%s: %s", key, err)
        except Exception:
            log.exception("Sync failed for %s", key)
        finally:
            with self._lock:
                self.running.pop(key, None)


def connection(request: Request) -> Iterator[sqlite3.Connection]:
    con = db.connect(request.app.state.path)
    try:
        yield con
    finally:
        con.close()


Con = Annotated[sqlite3.Connection, Depends(connection)]


def notice_filter(
    agency: Many,
    state: Many,
    set_aside: Many,
    naics: Many,
    q: Annotated[str, Query(max_length=300)] = "",
    stage: Literal["open", "early", "award", "all"] = "open",
    due_within: Days = None,
    posted_within: Days = None,
) -> queries.NoticeFilter:
    return queries.NoticeFilter(
        q, stage, agency, state, set_aside, naics, due_within, posted_within
    )


def contract_filter(
    agency: Many,
    state: Many,
    naics: Many,
    q: Annotated[str, Query(max_length=300)] = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    ends_from: date | None = None,
    ends_to: date | None = None,
) -> queries.ContractFilter:
    return queries.ContractFilter(
        q, agency, state, naics, min_amount, max_amount, ends_from, ends_to
    )


def create_app(path: Path | None = None, sources: dict[str, Source] | None = None) -> FastAPI:
    path = path or db.default_path()
    sources = sources or SOURCES
    db.initialise(path)
    manager = SyncManager(path, sources)

    app = FastAPI(title="Recompete", version=__version__, docs_url="/api/docs", redoc_url=None)
    # Other websites can point a hostname at 127.0.0.1; only answer to our own names.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def same_site_writes(request: Request, call_next):
        """Stop other web pages from triggering actions here."""
        if request.method not in ("GET", "HEAD") and request.headers.get(
            "sec-fetch-site", "same-origin"
        ) not in ("same-origin", "none"):
            return JSONResponse({"detail": "Request came from another site."}, 403)
        return await call_next(request)

    app.state.path = path

    @app.get("/api/status")
    def status(con: Con) -> dict:
        runs = queries.last_runs(con)
        return {
            "version": __version__,
            "sources": [
                {
                    "key": s.key,
                    "label": s.label,
                    "last_run": runs.get(s.key),
                    "progress": manager.running.get(s.key),
                }
                for s in sources.values()
            ],
        }

    @app.post("/api/sync/{key}", status_code=202)
    def sync(key: str) -> dict:
        if key not in sources:
            raise HTTPException(404, "No source with that name.")
        return {"started": manager.start(key)}

    @app.get("/api/facets")
    def facets(con: Con) -> dict:
        return queries.facets(con)

    @app.get("/api/notices")
    def notices(
        con: Con,
        f: Annotated[queries.NoticeFilter, Depends(notice_filter)],
        sort: Literal["deadline", "newest"] = "deadline",
        page: Page = 1,
    ) -> dict:
        return queries.list_notices(con, f, sort, page)

    @app.get("/api/notices/{notice_id}")
    def notice(con: Con, notice_id: str) -> dict:
        found = queries.get_notice(con, notice_id)
        if found is None:
            raise HTTPException(404, "That notice isn't in your database.")
        return found

    @app.get("/api/contracts")
    def contracts(
        con: Con,
        f: Annotated[queries.ContractFilter, Depends(contract_filter)],
        sort: Literal["ending", "value"] = "ending",
        page: Page = 1,
    ) -> dict:
        return queries.list_contracts(con, f, sort, page)

    @app.get("/api/contracts/timeline")
    def timeline(
        con: Con, f: Annotated[queries.ContractFilter, Depends(contract_filter)]
    ) -> list[dict]:
        return queries.contract_timeline(con, f)

    @app.get("/api/contracts/{contract_id}")
    def contract(con: Con, contract_id: str) -> dict:
        found = queries.get_contract(con, contract_id)
        if found is None:
            raise HTTPException(404, "That contract isn't in your database.")
        return found

    @app.get("/api/{rest:path}", include_in_schema=False)
    def unknown(rest: str):
        raise HTTPException(404, "Not found.")

    web = Path(str(resources.files("recompete"))) / "web_dist"
    if (web / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

        @app.get("/{rest:path}", include_in_schema=False)
        def page(rest: str) -> FileResponse:
            """Every other address is a screen inside the web app."""
            return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

    return app
