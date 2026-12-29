"""Read-only queries behind the web API."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta

from recompete.store import versions

PAGE_SIZE = 50

NOTICE_LIST = (
    "id, source, title, kind, type_label, url, posted, deadline, deadline_utc, solicitation, "
    "agency, subagency, office, set_aside_code, set_aside, naics, psc, state, city, country, "
    "first_seen, changed_at, substr(description, 1, 280) AS excerpt, level, reasons, grade"
)
# A notice you can still answer that is linked to the contract.
REPLACEMENT_OUT = (
    "EXISTS (SELECT 1 FROM links JOIN notices n ON n.id = links.notice_id "
    "WHERE links.contract_id = contracts.id AND n.active = 1 AND n.latest = 1 "
    "AND ((n.kind = 'open' AND n.deadline_utc >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now')) "
    "OR (n.kind = 'early' AND (n.deadline_utc = '' "
    "OR n.deadline_utc >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now')))))"
)
CONTRACT_LIST = (
    "id, source, award_id, incumbent, url, start_date, end_date, amount, "
    "agency, subagency, funding_agency, funding_subagency, naics, naics_label, psc, psc_label, "
    "state, award_type, last_modified, substr(description, 1, 280) AS excerpt, "
    f"level, reasons, grade, {REPLACEMENT_OUT} AS replacement_out"
)


def phrase(text: str) -> str:
    """One exact phrase, quoted so nothing in it is read as query syntax."""
    tokens = re.findall(r"\w+", text)
    return '"' + " ".join(tokens) + '"' if tokens else ""


def match_expression(text: str) -> str:
    """Turn what someone typed into a safe full-text query.

    Quoted phrases stay together, and the last word matches as a prefix so
    results keep up with typing.
    """
    terms = []
    for quoted, word in re.findall(r'"([^"]+)"|(\S+)', text):
        if term := phrase(quoted or word):
            terms.append(term)
    if terms and not text.rstrip().endswith('"'):
        terms[-1] += "*"
    return " ".join(terms)


@dataclass
class Where:
    parts: list[str] = field(default_factory=list)
    args: list = field(default_factory=list)

    def add(self, sql: str, *args) -> None:
        self.parts.append(sql)
        self.args += args

    def any_of(self, column: str, values: list[str]) -> None:
        if values:
            self.add(f"{column} IN ({', '.join('?' * len(values))})", *values)

    def codes(self, column: str, prefixes: list[str]) -> None:
        """Industry codes nest, so 54 covers 541511."""
        clean = [p for p in prefixes if p.isalnum()]
        if clean:
            likes = " OR ".join(f"{column} LIKE ?" for _ in clean)
            self.add(f"({likes})", *(f"{p}%" for p in clean))

    def search(self, table: str, text: str) -> bool:
        expression = match_expression(text)
        if expression:
            self.add(
                f"{table}.rowid IN (SELECT rowid FROM {table}_fts WHERE {table}_fts MATCH ?)",
                expression,
            )
        return bool(expression)

    @property
    def sql(self) -> str:
        return " AND ".join(self.parts) or "1"


def _joined(table: str, fit: int | None) -> str:
    """The table with each record's match. Asking for a fit leaves the rest out."""
    return f"{table} {'' if fit else 'LEFT '}JOIN matches ON matches.record_id = {table}.id"


def _with_reasons(row: sqlite3.Row) -> dict:
    record = dict(row)
    record["reasons"] = json.loads(record["reasons"]) if record["reasons"] else None
    return record


def _page(con, source, columns, where: Where, order: str, page: int, size: int) -> dict:
    total = con.execute(f"SELECT count(*) FROM {source} WHERE {where.sql}", where.args)
    rows = con.execute(
        f"SELECT {columns} FROM {source} WHERE {where.sql} ORDER BY {order} LIMIT ? OFFSET ?",
        [*where.args, size, (page - 1) * size],
    )
    return {
        "total": total.fetchone()[0],
        "page": page,
        "page_size": size,
        "items": [_with_reasons(r) for r in rows],
    }


def _everything(con: sqlite3.Connection, table: str, f, where_for, total: int) -> dict:
    """How many records match when fit is ignored, so a search never looks emptier than it is."""
    if not f.fit or (total and not f.q):
        return {"everything": None}
    where = where_for(replace(f, fit=None))
    count = con.execute(f"SELECT count(*) FROM {table} WHERE {where.sql}", where.args)
    return {"everything": count.fetchone()[0]}


def _match(con: sqlite3.Connection, record_id: str) -> dict:
    row = con.execute(
        "SELECT level, reasons, grade FROM matches WHERE record_id = ?", (record_id,)
    ).fetchone()
    return _with_reasons(row) if row else {"level": None, "reasons": None, "grade": None}


def _links(con: sqlite3.Connection, columns: str, join: str, where: str, value: str) -> list[dict]:
    rows = con.execute(
        f"SELECT {columns}, links.kind AS link, links.reasons FROM links JOIN {join} "
        f"WHERE links.{where} = ? ORDER BY links.kind = 'named' DESC, links.score DESC",
        (value,),
    )
    return [_with_reasons(r) for r in rows]


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class NoticeFilter:
    q: str = ""
    stage: str = "live"  # live (open or early), open, early, award, all
    agency: list[str] = field(default_factory=list)
    state: list[str] = field(default_factory=list)
    set_aside: list[str] = field(default_factory=list)
    naics: list[str] = field(default_factory=list)
    due_within: int | None = None  # days
    posted_within: int | None = None  # days
    fit: int | None = None  # lowest match level to include


def notice_where(f: NoticeFilter) -> Where:
    where = Where()
    where.add("active = 1 AND latest = 1")
    current = datetime.now(UTC)
    if f.stage == "live":
        where.add(
            "((kind = 'open' AND deadline_utc >= ?) OR "
            "(kind = 'early' AND (deadline_utc = '' OR deadline_utc >= ?)))",
            _utc(current),
            _utc(current),
        )
    elif f.stage == "open":
        where.add("kind = 'open' AND deadline_utc >= ?", _utc(current))
    elif f.stage == "early":
        where.add("kind = 'early' AND (deadline_utc = '' OR deadline_utc >= ?)", _utc(current))
    elif f.stage == "award":
        where.add("kind = 'award'")
    if f.due_within is not None:
        where.add(
            "deadline_utc BETWEEN ? AND ?",
            _utc(current),
            _utc(current + timedelta(days=f.due_within)),
        )
    if f.posted_within is not None:
        where.add("posted >= ?", (date.today() - timedelta(days=f.posted_within)).isoformat())
    where.any_of("agency", f.agency)
    where.any_of("state", f.state)
    where.any_of("set_aside_code", f.set_aside)
    where.codes("naics", f.naics)
    if f.fit:
        where.add("level >= ?", f.fit)
    where.search("notices", f.q)
    return where


def list_notices(
    con: sqlite3.Connection, f: NoticeFilter, sort: str, page: int = 1, size: int = PAGE_SIZE
) -> dict:
    order = {
        "fit": "level DESC, hits DESC, deadline_utc = '', deadline_utc, notices.rowid",
        "deadline": "deadline_utc = '', deadline_utc, notices.rowid",
        "newest": "posted DESC, notices.rowid",
    }[sort]
    source = _joined("notices", f.fit)
    found = _page(con, source, NOTICE_LIST, notice_where(f), order, page, size)
    return found | _everything(con, "notices", f, notice_where, found["total"])


def get_notice(con: sqlite3.Connection, notice_id: str) -> dict | None:
    row = con.execute("SELECT * FROM notices WHERE id = ?", (notice_id,)).fetchone()
    if row is None:
        return None
    notice = {k: row[k] for k in row.keys() if k not in ("rowid", "last_run")}  # noqa: SIM118
    notice["changes"] = [
        dict(r)
        for r in con.execute(
            "SELECT at, field, old, new FROM notice_changes WHERE notice_id = ? ORDER BY at DESC",
            (notice_id,),
        )
    ]
    notice["versions"] = []
    if row["solicitation"]:
        notice["versions"] = [
            dict(r)
            for r in con.execute(
                "SELECT id, title, type_label, posted, deadline, url, naics, solicitation "
                "FROM notices WHERE solicitation = ? AND agency = ? AND subagency = ? "
                "ORDER BY posted DESC, native_id DESC LIMIT 200",
                (row["solicitation"], row["agency"], row["subagency"]),
            )
        ]
        for same in versions.split(notice["versions"]):
            if any(v["id"] == notice_id for v in same):
                notice["versions"] = [v for v in same if v["id"] != notice_id][:50]
                break
    notice["contracts"] = _links(
        con,
        "c.id, c.description, c.psc_label, c.incumbent, c.amount, c.end_date",
        "contracts c ON c.id = links.contract_id",
        "notice_id",
        notice_id,
    )
    return notice | _match(con, notice_id)


@dataclass
class ContractFilter:
    q: str = ""
    agency: list[str] = field(default_factory=list)  # awarding or funding
    state: list[str] = field(default_factory=list)
    naics: list[str] = field(default_factory=list)
    min_amount: float | None = None
    max_amount: float | None = None
    ends_from: date | None = None
    ends_to: date | None = None
    fit: int | None = None
    replacement: bool = False  # only those with a linked notice still open


def contract_where(f: ContractFilter) -> Where:
    where = Where()
    if f.agency:
        marks = ", ".join("?" * len(f.agency))
        # One agency often buys on behalf of another, so check who pays as well.
        where.add(f"(agency IN ({marks}) OR funding_agency IN ({marks}))", *f.agency, *f.agency)
    where.any_of("state", f.state)
    where.codes("naics", f.naics)
    if f.min_amount is not None:
        where.add("amount >= ?", f.min_amount)
    if f.max_amount is not None:
        where.add("amount < ?", f.max_amount)
    if f.ends_from:
        where.add("end_date >= ?", f.ends_from.isoformat())
    if f.ends_to:
        where.add("end_date <= ?", f.ends_to.isoformat())
    if f.fit:
        where.add("level >= ?", f.fit)
    if f.replacement:
        where.add(REPLACEMENT_OUT)
    where.search("contracts", f.q)
    return where


def list_contracts(
    con: sqlite3.Connection, f: ContractFilter, sort: str, page: int = 1, size: int = PAGE_SIZE
) -> dict:
    order = {
        # One without a grade yet goes in the middle of its level.
        "fit": "level DESC, coalesce(grade, CASE level WHEN 3 THEN 85 WHEN 2 THEN 60 ELSE 25 END) "
        "DESC, hits DESC, end_date, contracts.rowid",
        "ending": "end_date, amount DESC, contracts.rowid",
        "value": "amount DESC, contracts.rowid",
    }[sort]
    source = _joined("contracts", f.fit)
    found = _page(con, source, CONTRACT_LIST, contract_where(f), order, page, size)
    return found | _everything(con, "contracts", f, contract_where, found["total"])


def contract_timeline(con: sqlite3.Connection, f: ContractFilter) -> list[dict]:
    """Contracts ending per month. Ignores the end-date filter, which it helps you choose."""
    return _months(con, replace(f, ends_from=None, ends_to=None))


def _months(con: sqlite3.Connection, f: ContractFilter) -> list[dict]:
    where = contract_where(f)
    rows = con.execute(
        "SELECT substr(end_date, 1, 7) AS month, count(*) AS count, sum(amount) AS amount "
        f"FROM {_joined('contracts', f.fit)} WHERE {where.sql} GROUP BY month ORDER BY month",
        where.args,
    )
    return [dict(r) for r in rows]


def get_contract(con: sqlite3.Connection, contract_id: str) -> dict | None:
    row = con.execute("SELECT * FROM contracts WHERE id = ?", (contract_id,)).fetchone()
    if row is None:
        return None
    contract = {k: row[k] for k in row.keys() if k not in ("rowid", "last_run")}  # noqa: SIM118
    contract["notices"] = _links(
        con,
        "n.id, n.title, n.kind, n.type_label, n.posted, n.deadline, n.deadline_utc",
        "notices n ON n.id = links.notice_id AND n.active = 1 AND n.latest = 1",
        "contract_id",
        contract_id,
    )
    return contract | _match(con, contract_id)


def overview(con: sqlite3.Connection, fit: int) -> dict:
    """The home screen: what fits, what closes next, and which contracts end within a year."""
    today = date.today()
    ahead = ContractFilter(fit=fit, ends_from=today, ends_to=today + timedelta(days=365))
    where = contract_where(ahead)
    contracts = _joined("contracts", fit)
    open_now = NoticeFilter(stage="open", fit=fit)

    def count(f: NoticeFilter) -> int:
        w = notice_where(f)
        sql = f"SELECT count(*) FROM {_joined('notices', fit)} WHERE {w.sql}"
        return con.execute(sql, w.args).fetchone()[0]

    recompetes = con.execute(
        f"SELECT count(*) AS count, sum(amount) AS amount FROM {contracts} WHERE {where.sql}",
        where.args,
    ).fetchone()
    return {
        "open": count(open_now),
        "open_strong": count(NoticeFilter(stage="open", fit=3)),
        "open_new": count(NoticeFilter(stage="open", fit=fit, posted_within=7)),
        "due_soon": count(NoticeFilter(stage="open", fit=fit, due_within=7)),
        "early": count(NoticeFilter(stage="early", fit=fit)),
        "recompetes": dict(recompetes),
        "closing": list_notices(con, open_now, "deadline", size=6)["items"],
        "best": list_notices(con, open_now, "fit", size=6)["items"],
        "months": _months(con, ahead),
        "agencies": [
            dict(r)
            for r in con.execute(
                "SELECT CASE WHEN funding_agency != '' THEN funding_agency ELSE agency END "
                f"AS value, count(*) AS count, sum(amount) AS amount FROM {contracts} "
                f"WHERE {where.sql} GROUP BY value ORDER BY amount DESC LIMIT 6",
                where.args,
            )
        ],
    }


def has_data(con: sqlite3.Connection) -> bool:
    found = "SELECT EXISTS (SELECT 1 FROM notices) OR EXISTS (SELECT 1 FROM contracts)"
    return bool(con.execute(found).fetchone()[0])


def _choices(con: sqlite3.Connection, value: str, table: str, where: Where, order: str) -> list:
    rows = con.execute(
        f"SELECT {value}, count(*) AS count FROM {table} WHERE {where.sql} "
        f"GROUP BY value ORDER BY {order}",
        where.args,
    )
    return [dict(r) for r in rows]


def notice_facets(con: sqlite3.Connection, f: NoticeFilter) -> dict:
    """Choices for the filter menus, each with how many records of this list it would show."""

    def choices(value: str, only: str, order: str) -> list:
        where = notice_where(f)
        where.add(only)
        return _choices(con, value, _joined("notices", f.fit), where, order)

    return {
        "agencies": choices("agency AS value", "agency != ''", "count DESC, value"),
        "states": choices(
            "state AS value", "length(state) = 2 AND country IN ('USA', '')", "value"
        ),
        "set_asides": choices(
            "set_aside_code AS value, max(set_aside) AS label",
            "set_aside_code != ''",
            "count DESC, value",
        ),
    }


def contract_facets(con: sqlite3.Connection, f: ContractFilter) -> dict:
    where = contract_where(f)
    listed = f"SELECT agency, funding_agency FROM {_joined('contracts', f.fit)} WHERE {where.sql}"
    agencies = con.execute(
        f"WITH listed AS ({listed}) "
        "SELECT agency AS value, count(*) AS count FROM (SELECT agency FROM listed "
        "UNION ALL SELECT funding_agency FROM listed WHERE funding_agency != agency) "
        "WHERE agency != '' GROUP BY agency ORDER BY count DESC, value",
        where.args,
    )
    where.add("state != ''")
    return {
        "agencies": [dict(r) for r in agencies],
        "states": _choices(con, "state AS value", _joined("contracts", f.fit), where, "value"),
    }


def last_runs(con: sqlite3.Connection) -> dict[str, dict]:
    """The latest run for each source, plus when it last succeeded."""
    runs = {}
    for row in con.execute(
        "SELECT * FROM sync_runs WHERE id IN (SELECT max(id) FROM sync_runs GROUP BY source)"
    ):
        runs[row["source"]] = dict(row)
    for row in con.execute(
        "SELECT source, max(finished) AS at FROM sync_runs WHERE status = 'done' GROUP BY source"
    ):
        runs[row["source"]]["last_success"] = row["at"]
    return runs
