"""The local web server: a JSON API plus the built web app."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from recompete import __version__
from recompete.ai import choosing, drafting, grading, providers, reading
from recompete.matching import asking, held, links, rules, unused
from recompete.matching import profile as profiles
from recompete.sources import SOURCES, Source, SourceError
from recompete.sources.base import Progress
from recompete.store import db, queries

log = logging.getLogger("recompete")
MATCH_EVERY = 60  # seconds, during a first download
GRADES_EVERY = 10  # seconds between looks at whether the grades are in

Many = Annotated[list[str], Query(default_factory=list, max_length=60)]
Page = Annotated[int, Query(ge=1, le=10_000)]
Days = Annotated[int | None, Query(ge=0, le=3650)]
Fit = Annotated[int | None, Query(ge=1, le=3, description="3 strong, 2 good, 1 possible")]


class WebsiteRequest(BaseModel):
    address: str = Field(min_length=3, max_length=500)


class DraftRequest(BaseModel):
    text: str = Field(min_length=reading.ENOUGH, max_length=2_000_000)
    model: str = Field(max_length=200)


class HeldRequest(BaseModel):
    names: list[Annotated[str, Field(max_length=300)]] = Field(min_length=1, max_length=8)
    keywords: list[profiles.Term] = Field(default_factory=list, max_length=120)


class WordsRequest(BaseModel):
    profile: profiles.Profile
    model: str = Field(max_length=200)


class QuestionsRequest(BaseModel):
    profile: profiles.Profile
    asked: list[profiles.Example] = Field(default_factory=list, max_length=200)


class ProfileUpdate(profiles.Profile):
    updated: str | None = None  # as it was when this copy was read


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
        first, matched = self._never_finished(key), time.monotonic()

        def progress(message: str, fraction: float | None) -> None:
            nonlocal matched
            self.running[key] = {"message": message, "fraction": fraction}
            # The first download is long, so match what has arrived as it goes.
            if first and time.monotonic() - matched >= MATCH_EVERY:
                self._match(None)
                matched = time.monotonic()

        try:
            db.sync(self.path, self.sources[key], progress)
        except SourceError as err:
            log.warning("%s: %s", key, err)
        except Exception:
            log.exception("Sync failed for %s", key)
        try:
            # After a failure too, since part of the data may have arrived.
            first = False
            progress("Matching to your profile", None)
            self._match(progress)
        finally:
            with self._lock:
                self.running.pop(key, None)

    def _never_finished(self, key: str) -> bool:
        con = db.connect(self.path)
        try:
            return "last_success" not in queries.last_runs(con).get(key, {})
        finally:
            con.close()

    def _match(self, progress: Progress | None) -> None:
        """Match to the profile and, at the end of an update, link contracts to notices."""
        con = db.connect(self.path)
        try:
            rules.refresh(con)
            if progress:
                progress("Linking contracts to notices", None)
                links.refresh(con)
        except Exception:
            log.exception("Matching failed")
        finally:
            con.close()


class Grader:
    """Waits for the grades of contracts that were sent, also ones sent before a restart."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._waiting = False

    def start(self, con: sqlite3.Connection) -> None:
        with self._lock:  # two clicks must not pay twice
            grading.start(con)
        self.wait()

    def wait(self) -> None:
        with self._lock:
            if self._waiting:
                return
            self._waiting = True
        threading.Thread(target=self._run, name="grades", daemon=True).start()

    def _run(self) -> None:
        con = db.connect(self.path)
        try:
            while True:
                if not self._finished(con):
                    time.sleep(GRADES_EVERY)
                    continue
                with self._lock:  # more may have been sent since
                    if not grading.running(con):
                        self._waiting = False
                        return
        except BaseException:
            with self._lock:
                self._waiting = False
            raise
        finally:
            con.close()

    def _finished(self, con: sqlite3.Connection) -> bool:
        try:
            return grading.finish(con)
        except providers.AIError as err:
            # The grades stay at Anthropic for weeks, so a lost connection only means a later try.
            log.warning("Grades: %s", err)
            if not grading.overdue(con):
                return False
            grading.give_up(con, f"The grades never arrived. {err}")
            return True
        except Exception:
            log.exception("Grading failed")
            grading.give_up(con, "The grades couldn't be read. Try again.")
            return True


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
    stage: Literal["live", "open", "early", "award", "all"] = "live",
    due_within: Days = None,
    posted_within: Days = None,
    fit: Fit = None,
) -> queries.NoticeFilter:
    return queries.NoticeFilter(
        q, stage, agency, state, set_aside, naics, due_within, posted_within, fit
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
    fit: Fit = None,
    replacement: bool = False,
) -> queries.ContractFilter:
    return queries.ContractFilter(
        q, agency, state, naics, min_amount, max_amount, ends_from, ends_to, fit, replacement
    )


def create_app(path: Path | None = None, sources: dict[str, Source] | None = None) -> FastAPI:
    path = path or db.default_path()
    sources = sources or SOURCES
    db.initialise(path)
    # Notices close and the matching rules improve, so match again on every start.
    con = db.connect(path)
    try:
        with con:
            db.mark_latest(con)
        rules.refresh(con)
    finally:
        con.close()
    manager = SyncManager(path, sources)
    grader = Grader(path)
    grader.wait()
    # Links from an earlier version are out of date or missing. Making them takes seconds.
    threading.Thread(target=links.fill, args=(path,), name="links", daemon=True).start()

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

    @app.exception_handler(reading.ReadError)
    @app.exception_handler(providers.AIError)
    async def explained(_: Request, err: Exception):
        """These messages are written for the person using the app."""
        return JSONResponse({"detail": str(err)}, 422)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, err: RequestValidationError):
        message = str(err.errors()[0]["msg"]).removeprefix("Value error, ")
        return JSONResponse({"detail": message}, 422)

    app.state.path = path

    @app.get("/api/status")
    def status(con: Con) -> dict:
        runs = queries.last_runs(con)
        return {
            "version": __version__,
            "has_data": queries.has_data(con),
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

    @app.get("/api/facets/notices")
    def notice_facets(con: Con, f: Annotated[queries.NoticeFilter, Depends(notice_filter)]) -> dict:
        return queries.notice_facets(con, f)

    @app.get("/api/facets/contracts")
    def contract_facets(
        con: Con, f: Annotated[queries.ContractFilter, Depends(contract_filter)]
    ) -> dict:
        return queries.contract_facets(con, f)

    @app.get("/api/notices")
    def notices(
        con: Con,
        f: Annotated[queries.NoticeFilter, Depends(notice_filter)],
        sort: Literal["fit", "deadline", "newest"] = "deadline",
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
        sort: Literal["fit", "ending", "value"] = "ending",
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

    @app.get("/api/overview")
    def overview(con: Con, fit: Annotated[int, Query(ge=1, le=3)] = 2) -> dict:
        return queries.overview(con, fit)

    @app.get("/api/profile")
    def read_profile(con: Con) -> dict | None:
        return profiles.load(con)

    @app.put("/api/profile")
    def save_profile(con: Con, sent: ProfileUpdate) -> dict:
        if not sent.keywords and not sent.naics:
            raise HTTPException(422, "Add at least one keyword or industry code.")
        profile = profiles.Profile.model_validate(sent.model_dump(exclude={"updated"}))
        try:
            saved = profiles.replace(con, profile, sent.updated)
        except profiles.Outdated:
            raise HTTPException(409, "Your company was changed in another window.") from None
        rules.refresh(con)
        return saved

    @app.post("/api/profile/preview")
    async def preview_profile(request: Request, con: Con, profile: profiles.Profile):
        """Counts what would fit. Stops as soon as the page no longer waits for the answer.

        The form asks again after every change, and counts nobody waits for would slow down a save.
        """
        unwanted = threading.Event()
        con.set_progress_handler(unwanted.is_set, 1_000)
        counting = asyncio.ensure_future(run_in_threadpool(rules.preview, con, profile))
        # The body has been read, so the next message says that the page is gone.
        gone = asyncio.ensure_future(request.receive())
        try:
            await asyncio.wait({counting, gone}, return_when=asyncio.FIRST_COMPLETED)
            if not counting.done():
                unwanted.set()
            return await counting
        except sqlite3.OperationalError:
            if not unwanted.is_set():
                raise
            return Response(status_code=499)  # nobody is there to read it
        finally:
            gone.cancel()

    @app.get("/api/holders")
    def holders(con: Con, name: Annotated[str, Query(max_length=120)] = "") -> list[dict]:
        return held.holders(con, name)

    @app.post("/api/profile/from-contracts")
    def from_contracts(request: HeldRequest, con: Con) -> dict:
        return held.suggest(con, request.names, request.keywords)

    @app.post("/api/profile/questions")
    def questions(request: QuestionsRequest, con: Con) -> list[dict]:
        return asking.questions(con, request.profile, request.asked)

    @app.post("/api/profile/read-website")
    def read_website(request: WebsiteRequest) -> reading.Reading:
        return reading.read_website(request.address)

    @app.post("/api/profile/read-document")
    async def read_document(
        request: Request, name: Annotated[str, Query(max_length=300)]
    ) -> reading.Reading:
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > reading.MAX_BYTES:
                raise HTTPException(413, "Use a file under 15 MB.")
        return await run_in_threadpool(reading.read_document, name, bytes(body))

    @app.post("/api/profile/draft")
    def draft_profile(request: DraftRequest, con: Con) -> dict:
        model = providers.find(request.model)
        draft = drafting.draft(model, request.text)
        if model.ollama:
            # Small models make up industry codes. Use the ones agencies put on this kind of work.
            wanted = profiles.Profile.model_validate({"keywords": draft["profile"]["keywords"]})
            draft["profile"]["naics"] = rules.preview(con, wanted)["suggested_naics"]
        return {**draft, "codes_from_records": model.ollama}

    @app.post("/api/profile/words")
    def choose_words(request: WordsRequest, con: Con) -> dict:
        """Words to offer. Nothing is saved, and the model sees a word list, not the contracts."""
        p = request.profile
        if not p.naics or not p.summary:
            raise HTTPException(422, "Say what the company does and add an industry first.")
        model = providers.find(request.model)
        words = unused.unused(con, p)
        if not words:
            return {"read": 0, "words": []}
        return choosing.choose(model, p, words)

    @app.get("/api/grading")
    def grading_state(con: Con) -> dict:
        return grading.state(con, providers.claude_ready())

    @app.post("/api/grading", status_code=202)
    def grade(con: Con) -> dict:
        """Sends contracts that fit to Claude, which costs money. Only when the person clicks."""
        grader.start(con)
        return grading.state(con, True)

    @app.get("/api/ai")
    def ai() -> dict:
        return providers.available()

    @app.get("/api/industries")
    def industries() -> dict[str, str]:
        return profiles.industries()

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
