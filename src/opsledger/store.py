"""Storage on SQLite or PostgreSQL. Files are kept as received; results are recomputed from them.

The same tables hold the reading queue, so no separate message broker is needed. A job is claimed
with a single conditional update, which is safe with several workers on either database.
"""

import re
import secrets
import threading
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    Float,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    func,
    insert,
    inspect,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError

from . import auth, corrections
from .extract import Document, ExtractError, extract

metadata = MetaData()
FILES = Table(
    "files", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("po", String(200), index=True),
    Column("name", String(500)),
    Column("data", LargeBinary),
    Column("supplier", String(300), server_default=""),
)
DECISIONS = Table(
    "decisions", metadata,
    Column("seq", BigInteger),
    Column("po", String(500), index=True),
    Column("issue", String(500)),
    Column("decision", String(20)),
    Column("note", Text),
    Column("at", String(30)),
    Column("seen", Text, server_default=""),
)
LINKS = Table(
    "links", metadata,
    Column("po", String(500), primary_key=True),
    Column("billed_sku", String(500), primary_key=True),
    Column("po_sku", String(500)),
)
JOBS = Table(
    "jobs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(500)),
    Column("data", LargeBinary),
    Column("status", String(10), index=True),
    Column("detail", Text, server_default=""),
    Column("claimed", Float),
)
FIXES = Table(
    "corrections", metadata,
    Column("seq", BigInteger),
    Column("file_id", Integer, index=True),
    Column("page", Integer),
    Column("line", Integer),
    Column("action", String(10)),
    Column("sku", String(500), server_default=""),
    Column("description", String(1000), server_default=""),
    Column("quantity", String(40), server_default=""),
    Column("unit_price", String(40), server_default=""),
    Column("text", Text, server_default=""),
    Column("at", String(30)),
)
LEARNED = Table(
    "learned", metadata,
    Column("supplier", String(300), primary_key=True),
    Column("kind", String(12), primary_key=True),
    Column("key", String(700), primary_key=True),
    Column("value", String(700)),
)
USERS = Table(
    "users", metadata,
    Column("name", String(100), primary_key=True),
    Column("role", String(10)),
    Column("password", String(200)),
)
SESSIONS = Table(
    "sessions", metadata,
    Column("token", String(100), primary_key=True),
    Column("name", String(100)),
    Column("expires", Float),
)
AUDIT = Table(
    "audit", metadata,
    Column("number", Integer, primary_key=True, autoincrement=False),
    Column("at", String(30)),
    Column("who", String(100)),
    Column("action", String(60)),
    Column("detail", Text),
    Column("hash", String(64)),
)
# Columns added after the first release, with the SQL that adds them to an older database.
ADDED = {("decisions", "seen"): "TEXT DEFAULT ''", ("decisions", "seq"): "BIGINT",
         ("files", "supplier"): "VARCHAR(300) DEFAULT ''"}
STUCK_AFTER = 600  # seconds before a job claimed by a worker that died is offered again
COMPANY_WORDS = {"ltd", "limited", "inc", "incorporated", "llc", "llp", "pvt", "private", "co", "corp",
                 "gmbh", "plc", "the"}


def supplier_key(name: str) -> str:
    """One supplier written slightly differently: 'Acme Traders Pvt. Ltd.' and 'ACME TRADERS'."""
    words = re.findall(r"[^\W_]+", name.casefold())
    return "-".join(w for w in words if w not in COMPANY_WORDS)


@dataclass(frozen=True)
class Order:
    """The documents of one purchase order from one supplier."""

    key: str
    po: str
    supplier: str
    file_ids: tuple[int, ...]


def database_url(where: str | Path) -> str:
    text_value = str(where)
    if "://" not in text_value:
        return f"sqlite:///{Path(text_value).as_posix()}"
    return text_value.replace("postgresql://", "postgresql+psycopg://", 1)


class Store:
    def __init__(self, where: str | Path) -> None:
        url = database_url(where)
        options: dict[str, Any] = {"connect_args": {"timeout": 30}} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, **options)
        metadata.create_all(self.engine)
        self._upgrade()
        self._read: dict[int, Document] = {}  # reading a scan is slow, so keep the result
        self._saving = threading.Lock()  # so that two uploads of one file cannot both find it new

    def _upgrade(self) -> None:
        existing = inspect(self.engine)
        with self.engine.begin() as db:
            for (table, column), kind in ADDED.items():
                if column not in {c["name"] for c in existing.get_columns(table)}:
                    db.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))

    def _all(self, query: Any) -> list[Any]:
        with self.engine.connect() as db:
            return list(db.execute(query))

    def _change(self, statement: Any) -> Any:
        with self.engine.begin() as db:
            return db.execute(statement)

    # Files and orders

    def add(self, name: str, data: bytes) -> Document:
        document = extract(name, data)
        if not document.supplier and document.letterhead:
            known = {r["key"]: r["value"] for r in self.learned(kind="letterhead")}
            document = replace(document, supplier=known.get(document.letterhead, ""))
        with self._saving:
            if not self._all(select(FILES.c.id).where(FILES.c.data == data)):
                self._change(insert(FILES).values(
                    po=document.po_number, name=name, data=data, supplier=document.supplier
                ))
        return document

    def orders(self) -> list[Order]:
        """Group files by PO, and by supplier where two suppliers use the same PO number."""
        columns = select(FILES.c.id, FILES.c.po, FILES.c.supplier).order_by(FILES.c.po, FILES.c.id)
        by_po: dict[str, list[tuple[int, str]]] = {}
        for row in self._all(columns):
            by_po.setdefault(row.po, []).append((row.id, row.supplier or ""))
        orders = []
        for po, files in by_po.items():
            names: dict[str, str] = {}
            for _, name in files:
                if supplier_key(name):
                    names.setdefault(supplier_key(name), name)
            if len(names) <= 1:
                supplier = next(iter(names.values()), "")
                orders.append(Order(po, po, supplier, tuple(i for i, _ in files)))
                continue
            for key in [*names, ""]:
                ids = tuple(i for i, name in files if supplier_key(name) == key)
                if ids:
                    orders.append(Order(f"{po}~{key}", po, names.get(key, ""), ids))
        return orders

    def order(self, key: str) -> Order | None:
        return next((o for o in self.orders() if o.key == key), None)

    def documents(self, order: Order) -> list[tuple[int, str, Document]]:
        found = []
        query = select(FILES.c.id, FILES.c.name, FILES.c.supplier).where(FILES.c.id.in_(order.file_ids))
        for row in self._all(query.order_by(FILES.c.id)):
            if row.id not in self._read:
                data = self._all(select(FILES.c.data).where(FILES.c.id == row.id))[0].data
                self._read[row.id] = extract(row.name, data)
            document = corrections.apply(self._read[row.id], self.corrections(row.id))
            document = self._taught(document, row.id, supplier_key(row.supplier or ""))
            document = replace(document, supplier=row.supplier or "", file_id=row.id)
            found.append((row.id, row.name, document))
        return found

    def file(self, file_id: int) -> tuple[str, bytes] | None:
        rows = self._all(select(FILES.c.name, FILES.c.data).where(FILES.c.id == file_id))
        return (rows[0].name, rows[0].data) if rows else None

    def correct(self, file_id: int, page: int, line: int, action: str, **values: str) -> None:
        self._change(insert(FIXES).values(
            seq=time.time_ns(), file_id=file_id, page=page, line=line, action=action,
            at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"), **values,
        ))

    def corrections(self, file_id: int) -> list[dict[str, Any]]:
        """Every correction ever made to this file, oldest first."""
        query = select(FIXES).where(FIXES.c.file_id == file_id).order_by(FIXES.c.seq)
        return [dict(row._mapping) for row in self._all(query)]

    # What has been learned about a supplier from a person's own corrections

    def learn(self, supplier: str, kind: str, key: str, value: str) -> None:
        if not supplier or not key:
            return
        self.forget(supplier, kind, key)
        self._change(insert(LEARNED).values(supplier=supplier, kind=kind, key=key, value=value))

    def forget(self, supplier: str, kind: str, key: str) -> None:
        c = LEARNED.c
        self._change(delete(LEARNED).where(c.supplier == supplier, c.kind == kind, c.key == key))

    def learned(self, supplier: str | None = None, kind: str | None = None) -> list[dict[str, str]]:
        query = select(LEARNED).order_by(LEARNED.c.supplier, LEARNED.c.kind, LEARNED.c.key)
        if supplier is not None:
            query = query.where(LEARNED.c.supplier == supplier)
        if kind is not None:
            query = query.where(LEARNED.c.kind == kind)
        return [dict(row._mapping) for row in self._all(query)]

    def _taught(self, document: Document, file_id: int, supplier: str) -> Document:
        """Apply this supplier's rules. A correction made to this very file is left as it is."""
        if not supplier:
            return document
        rules = self.learned(supplier=supplier)
        aliases = {r["key"]: r["value"] for r in rules if r["kind"] == "alias"}
        ignored = {r["key"] for r in rules if r["kind"] == "ignore"}
        by_hand = set(corrections.standing(self.corrections(file_id)))

        def skip(page: int, line: int, words: str) -> bool:
            return (page, line) not in by_hand and corrections.pattern(words) in ignored

        return replace(
            document,
            items=tuple(
                replace(i, sku=aliases.get(i.sku, i.sku)) for i in document.items
                if not skip(i.evidence.page, i.evidence.line, i.evidence.text)
            ),
            unread=tuple(u for u in document.unread if not skip(u.page, u.line, u.text)),
        )

    def supplier_of(self, file_id: int) -> str:
        rows = self._all(select(FILES.c.supplier).where(FILES.c.id == file_id))
        return supplier_key(rows[0].supplier or "") if rows else ""

    def set_supplier(self, file_id: int, supplier: str) -> bool:
        if (found := self.file(file_id)) and supplier.strip():
            try:
                head = extract(*found).letterhead
            except ExtractError:
                head = ""
            self.learn(head and supplier_key(supplier), "letterhead", head, supplier.strip())
        statement = update(FILES).where(FILES.c.id == file_id).values(supplier=supplier.strip())
        return bool(self._change(statement).rowcount)

    def remove(self, file_id: int) -> bool:
        self._read.pop(file_id, None)
        self._change(delete(FIXES).where(FIXES.c.file_id == file_id))
        return bool(self._change(delete(FILES).where(FILES.c.id == file_id)).rowcount)

    # Decisions and links. An order that was split by supplier keeps what was recorded before.

    def decide(self, order: str, issue: str, decision: str, note: str, seen: str) -> None:
        self._change(insert(DECISIONS).values(
            seq=time.time_ns(), po=order, issue=issue, decision=decision, note=note, seen=seen,
            at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        ))

    def history(self, order: str) -> list[dict[str, str]]:
        """Every decision ever made, oldest first. Nothing is overwritten."""
        c = DECISIONS.c
        query = select(c.issue, c.decision, c.note, c.at, c.seen).where(
            c.po.in_([order, order.split("~")[0]])
        ).order_by(func.coalesce(c.seq, 0), c.at)
        return [dict(row._mapping) for row in self._all(query)]

    def link(self, order: str, billed_sku: str, po_sku: str) -> None:
        self.unlink(order, billed_sku)
        self._change(insert(LINKS).values(po=order, billed_sku=billed_sku, po_sku=po_sku))

    def unlink(self, order: str, billed_sku: str) -> None:
        keys = [order, order.split("~")[0]]
        self._change(delete(LINKS).where(LINKS.c.po.in_(keys), LINKS.c.billed_sku == billed_sku))

    def links(self, order: str) -> dict[str, str]:
        query = select(LINKS).where(LINKS.c.po.in_([order, order.split("~")[0]])).order_by(LINKS.c.po)
        return {row.billed_sku: row.po_sku for row in self._all(query)}

    # People

    def add_user(self, name: str, role: str, password: str) -> None:
        if role not in auth.ROLES or not name.strip() or len(password) < 8:
            raise ValueError("A user needs a name, a role (clerk or manager) and 8 or more characters")
        self._change(delete(USERS).where(USERS.c.name == name))
        self._change(delete(SESSIONS).where(SESSIONS.c.name == name))
        self._change(insert(USERS).values(name=name, role=role, password=auth.hash_password(password)))
        self.record("command line", "set user", f"{name} as {role}")

    def has_users(self) -> bool:
        return bool(self._all(select(USERS.c.name).limit(1)))

    def login(self, name: str, password: str) -> str | None:
        rows = self._all(select(USERS.c.password).where(USERS.c.name == name))
        # Hash even for an unknown name, so the time taken does not reveal which names exist.
        stored = rows[0].password if rows else auth.hash_password("nobody")
        if not auth.password_matches(password, stored) or not rows:
            self.record(name[:100], "sign-in refused", "")
            return None
        token = secrets.token_urlsafe(32)
        expires = time.time() + auth.SESSION_SECONDS
        self._change(delete(SESSIONS).where(SESSIONS.c.expires < time.time()))
        self._change(insert(SESSIONS).values(token=token, name=name, expires=expires))
        self.record(name, "signed in", "")
        return token

    def logout(self, token: str) -> None:
        self._change(delete(SESSIONS).where(SESSIONS.c.token == token))

    def who(self, token: str) -> tuple[str, str] | None:
        """(name, role) of a live session."""
        query = select(USERS.c.name, USERS.c.role).join(SESSIONS, SESSIONS.c.name == USERS.c.name)
        rows = self._all(query.where(SESSIONS.c.token == token, SESSIONS.c.expires > time.time()))
        return (rows[0].name, rows[0].role) if rows else None

    # The log

    def record(self, who: str, action: str, detail: str) -> None:
        for _ in range(20):  # another process may take the next number first
            last = self._all(select(AUDIT.c.number, AUDIT.c.hash).order_by(AUDIT.c.number.desc()).limit(1))
            number, previous = (last[0].number + 1, last[0].hash) if last else (1, "")
            at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
            try:
                self._change(insert(AUDIT).values(
                    number=number, at=at, who=who, action=action, detail=detail,
                    hash=auth.entry_hash(previous, at, who, action, detail),
                ))
                return
            except IntegrityError:
                continue
        raise RuntimeError("Could not write the log")

    def audit(self) -> tuple[list[dict[str, Any]], int]:
        """Every entry, and the number of the first one that does not check out (0 if all do)."""
        entries = [dict(r._mapping) for r in self._all(select(AUDIT).order_by(AUDIT.c.number))]
        previous = ""
        for position, e in enumerate(entries, start=1):
            expected = auth.entry_hash(previous, e["at"], e["who"], e["action"], e["detail"])
            if e["number"] != position or e["hash"] != expected:
                return entries, position
            previous = e["hash"]
        return entries, 0

    # The reading queue

    def enqueue(self, name: str, data: bytes) -> int:
        statement = insert(JOBS).values(name=name, data=data, status="queued", detail="")
        return int(self._change(statement).inserted_primary_key[0])

    def job(self, job_id: int) -> dict[str, Any] | None:
        c = JOBS.c
        rows = self._all(select(c.id, c.name, c.status, c.detail).where(c.id == job_id))
        return dict(rows[0]._mapping) if rows else None

    def work_one(self) -> bool:
        """Read the oldest waiting file. False when there is nothing to do."""
        c = JOBS.c
        self._change(update(JOBS).where(c.status == "working", c.claimed < time.time() - STUCK_AFTER)
                     .values(status="queued"))
        for row in self._all(select(c.id).where(c.status == "queued").order_by(c.id).limit(5)):
            claim = update(JOBS).where(c.id == row.id, c.status == "queued")
            if not self._change(claim.values(status="working", claimed=time.time())).rowcount:
                continue  # another worker took it
            job = self._all(select(c.name, c.data).where(c.id == row.id))[0]
            try:
                document = self.add(job.name, job.data)
                values = {"status": "done", "detail": document.po_number, "data": b""}
            except ExtractError as error:
                values = {"status": "failed", "detail": str(error), "data": b""}
            except Exception as error:  # one bad file must not stop the queue
                values = {"status": "failed", "detail": f"{job.name}: {type(error).__name__}", "data": b""}
            self._change(update(JOBS).where(c.id == row.id).values(**values))
            return True
        return False
