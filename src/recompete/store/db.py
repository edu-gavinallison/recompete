"""Opening the database and writing synced records into it."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, fields
from datetime import UTC, date, datetime, timedelta
from importlib import resources
from itertools import islice
from pathlib import Path

from platformdirs import user_data_path

from recompete.models import Contract, Notice
from recompete.sources.base import Progress, Source, SourceError

BATCH = 1000
# Quick updates can miss a correction, so fetch everything again this often.
COMPLETE_EVERY = timedelta(days=30)

# Changes to these are recorded, because a bidder would want to know.
TRACKED = ("title", "type_label", "deadline", "set_aside", "naics", "description")


def default_path() -> Path:
    override = os.environ.get("RECOMPETE_DB")
    if override:
        return Path(override).expanduser()
    return user_data_path("recompete", appauthor=False) / "recompete.db"


def connect(path: Path | str) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # The web server hands a request's connection between its worker threads.
    con = sqlite3.connect(path, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    return con


def initialise(path: Path | str) -> None:
    con = connect(path)
    try:
        con.executescript(
            resources.files("recompete.store").joinpath("schema.sql").read_text("utf-8")
        )
        columns = {row["name"] for row in con.execute("PRAGMA table_info(sync_runs)")}
        if "scope" not in columns:  # made by an earlier version
            con.execute("ALTER TABLE sync_runs ADD COLUMN scope TEXT NOT NULL DEFAULT ''")
            con.execute("ALTER TABLE sync_runs ADD COLUMN complete INTEGER NOT NULL DEFAULT 1")
        # A run this old belongs to a process that has gone away. Newer ones may
        # be another copy of Recompete still working.
        con.execute(
            "UPDATE sync_runs SET status = 'failed', message = 'Stopped before it finished.' "
            "WHERE status = 'running' "
            "AND started < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-3 hours')"
        )
        con.commit()
    finally:
        con.close()


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(slots=True)
class Result:
    added: int = 0
    changed: int = 0
    removed: int = 0
    total: int = 0


def _chunks(records: Iterable, size: int) -> Iterator[list]:
    iterator = iter(records)
    while chunk := list(islice(iterator, size)):
        yield chunk


class Writer:
    """Saves one source's records, noting what is new and what changed."""

    def __init__(
        self,
        con: sqlite3.Connection,
        record: type,
        run: int,
        end_dates: tuple[date, date] | None = None,
    ):
        self.con, self.run, self.end_dates = con, run, end_dates
        self.table = "notices" if record is Notice else "contracts"
        self.columns = [f.name for f in fields(record)]
        self.at = now()
        names = ["id", *self.columns, "first_seen", "changed_at", "last_run"]
        self._insert = (
            f"INSERT INTO {self.table} ({', '.join(names)}) "
            f"VALUES ({', '.join(':' + n for n in names)})"
        )
        self._update = (
            f"UPDATE {self.table} SET {', '.join(f'{c} = :{c}' for c in self.columns)}, "
            "changed_at = :changed_at, last_run = :last_run WHERE id = :id"
        )

    def save(self, batch: list[Notice | Contract], result: Result) -> None:
        # A source can repeat a record; the last copy wins.
        incoming = {r.id: r for r in batch}
        marks = ", ".join("?" * len(incoming))
        existing = {
            row["id"]: row
            for row in self.con.execute(
                f"SELECT * FROM {self.table} WHERE id IN ({marks})", list(incoming)
            )
        }
        inserts, updates, seen, changes = [], [], [], []
        for key, record in incoming.items():
            values = asdict(record)
            old = existing.get(key)
            if old is None and self.end_dates:
                first, last = self.end_dates
                if not first.isoformat() <= record.end_date <= last.isoformat():
                    continue
            stamped = values | {
                "id": key,
                "first_seen": self.at,
                "changed_at": self.at,
                "last_run": self.run,
            }
            if old is None:
                inserts.append(stamped)
            elif any(old[c] != values[c] for c in self.columns):
                updates.append(stamped)
                if self.table == "notices":
                    changes += [
                        (key, self.at, f, old[f], values[f]) for f in TRACKED if old[f] != values[f]
                    ]
            else:
                seen.append((self.run, key))
            if old is None or old["last_run"] != self.run:
                result.total += 1
        with self.con:
            self.con.executemany(self._insert, inserts)
            self.con.executemany(self._update, updates)
            self.con.executemany(f"UPDATE {self.table} SET last_run = ? WHERE id = ?", seen)
            self.con.executemany("INSERT INTO notice_changes VALUES (?, ?, ?, ?, ?)", changes)
        result.added += len(inserts)
        result.changed += len(updates)


def _retire_missing(con: sqlite3.Connection, source: str, run: int, total: int) -> int:
    """Mark notices that dropped out of a full snapshot as no longer active."""
    before = con.execute(
        "SELECT count(*) FROM notices WHERE source = ? AND active = 1 AND last_run != ?",
        (source, run),
    ).fetchone()[0]
    if before > total:
        # More vanished than arrived: far likelier a cut-off file than a real change.
        raise SourceError(
            "The file was much smaller than last time, so nothing was removed. Try again later."
        )
    con.execute(
        "UPDATE notices SET active = (last_run = ?) WHERE source = ? AND active != (last_run = ?)",
        (run, source, run),
    )
    return before


def _drop_contracts(
    con: sqlite3.Connection, source: Source, run: int, complete: bool, total: int
) -> int:
    """Remove contracts that ended too long ago, moved out of range or are no longer listed."""
    gone, args = [], [source.key]
    if bounds := source.end_dates():
        gone.append("end_date < ? OR end_date > ?")
        args += [d.isoformat() for d in bounds]
    if complete and source.scope_id:
        missing = con.execute(
            "SELECT count(*) FROM contracts WHERE source = ? AND last_run != ?", (source.key, run)
        ).fetchone()[0]
        if missing > total:
            raise SourceError("Far fewer contracts arrived than last time, so nothing was removed.")
        gone.append("last_run != ?")
        args.append(run)
    if not gone:
        return 0
    return con.execute(
        f"DELETE FROM contracts WHERE source = ? AND ({' OR '.join(gone)})", args
    ).rowcount


def _changes_since(con: sqlite3.Connection, source: Source) -> date | None:
    """The day to fetch changes from, or None when everything has to be fetched."""
    if not source.scope_id:
        return None
    last_complete, last = con.execute(
        "SELECT max(CASE WHEN complete THEN started END), max(started) FROM sync_runs "
        "WHERE source = ? AND status = 'done' AND scope = ?",
        (source.key, source.scope_id),
    ).fetchone()
    if not last_complete:
        return None
    age = datetime.now(UTC) - datetime.fromisoformat(last_complete)
    return datetime.fromisoformat(last).date() if age < COMPLETE_EVERY else None


def _mark_latest(con: sqlite3.Connection, source: str) -> None:
    """Amendments are posted as new notices; keep only the newest in listings."""
    con.execute(
        """
        WITH ranked AS (
          SELECT rowid AS r, CASE WHEN solicitation = '' THEN 1 ELSE row_number() OVER (
            PARTITION BY solicitation, agency, subagency ORDER BY posted DESC, native_id DESC
          ) = 1 END AS newest
          FROM notices WHERE source = ? AND active = 1
        )
        UPDATE notices SET latest = ranked.newest FROM ranked
        WHERE notices.rowid = ranked.r AND notices.latest != ranked.newest
        """,
        (source,),
    )


def sync(path: Path | str, source: Source, progress: Progress, everything: bool = False) -> Result:
    """Update one source: only what changed when that's possible, otherwise all of it."""
    con = connect(path)
    result = Result()
    since = None if everything else _changes_since(con, source)
    run = con.execute(
        "INSERT INTO sync_runs (source, started, status, scope, complete) "
        "VALUES (?, ?, 'running', ?, ?)",
        (source.key, now(), source.scope_id, since is None),
    ).lastrowid
    con.commit()
    status, message = "failed", ""
    try:
        writer = Writer(con, source.record, run, source.end_dates())
        records = source.fetch(progress) if since is None else source.fetch_changes(progress, since)
        for chunk in _chunks(records, BATCH):
            writer.save(chunk, result)
        with con:
            if source.full_snapshot:
                result.removed = _retire_missing(con, source.key, run, result.total)
            if source.record is Notice:
                _mark_latest(con, source.key)
            else:
                result.removed = _drop_contracts(con, source, run, since is None, result.total)
        con.execute("ANALYZE")
        status = "done"
        return result
    except SourceError as err:
        message = str(err)
        raise
    except Exception as err:
        message = f"Unexpected problem: {type(err).__name__}: {err}"
        raise
    finally:
        con.rollback()
        con.execute(
            "UPDATE sync_runs SET finished = ?, status = ?, message = ?, added = ?, changed = ?, "
            "removed = ?, total = ? WHERE id = ?",
            (now(), status, message, *asdict(result).values(), run),
        )
        con.commit()
        con.close()
