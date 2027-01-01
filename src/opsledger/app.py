"""HTTP API and the web screen."""

import csv
import io
import threading
import time
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi import Path as InPath
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import dispute, intake, pages
from .auth import SESSION_SECONDS
from .corrections import number, pattern
from .match import Issue, apply_links, at_risk, compare, cross_order_duplicates, match, price_history
from .reader import ExtractError
from .records import Document
from .store import Order, Store, supplier_key

MAX_BYTES = 5 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
DEMO = Path(__file__).parent / "demo"


# An id the database can hold; anything larger is refused before it reaches a query.
Id = Annotated[int, InPath(ge=0, le=2**63 - 1)]


class Decision(BaseModel):
    issue: str
    decision: Literal["approve", "reject", "query"]
    note: str = Field(default="", max_length=500)


class Link(BaseModel):
    billed_sku: str
    po_sku: str


class Correction(BaseModel):
    page: int = Field(ge=0, le=1_000_000)
    line: int = Field(ge=0, le=1_000_000)
    action: Literal["item", "ignore", "undo", "total"]
    sku: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=500)
    quantity: str = Field(default="", max_length=30)
    unit_price: str = Field(default="", max_length=30)


class Login(BaseModel):
    name: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Supplier(BaseModel):
    supplier: str = Field(max_length=200)


def create_app(
    database: str | Path = Path("opsledger.db"), work: bool = True, inbox: Path | None = None,
    approval_limit: Decimal = Decimal(100),
) -> FastAPI:
    """With work=False, queued files wait for a separate `opsledger --worker` process.

    Once a user exists, everyone must sign in, and a clerk may only approve amounts up to the limit.
    """
    store = Store(database)
    wake, stop = threading.Event(), threading.Event()

    def worker() -> None:
        while not stop.is_set():
            if inbox:
                intake.from_folder(store, inbox)
            if not store.work_one():
                wake.wait(2)
                wake.clear()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        thread = threading.Thread(target=worker, daemon=True) if work else None
        if thread:
            thread.start()
        yield
        stop.set()
        wake.set()
        if thread:
            thread.join(timeout=5)

    app = FastAPI(title="OpsLedger", lifespan=lifespan)
    failures: dict[str, list[float]] = {}

    @app.middleware("http")
    async def same_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Another website open in the browser must not be able to change the ledger."""
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def signed_in(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        user = store.who(request.cookies.get("session", ""))
        request.state.who, request.state.role = user or ("local", "manager")
        open_paths = ("/", "/api/login", "/api/me")
        path = request.url.path
        if path.startswith("/api") and path not in open_paths and not user and store.has_users():
            return JSONResponse({"detail": "Sign in first"}, status_code=401)
        response = await call_next(request)
        if request.method != "GET" and path.startswith("/api") and path != "/api/login":
            if response.status_code < 400:
                store.record(request.state.who, f"{request.method} {path}", "")
        return response

    # Only answer to local names, which blocks DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    def invoices() -> list[tuple[str, int, str, Document]]:
        return [
            (order.key, file_id, supplier_key(document.supplier), document)
            for order in store.orders()
            for file_id, _, document in store.documents(order)
            if document.kind == "invoice"
        ]

    def across_orders() -> dict[str, list[Issue]]:
        """Findings that only show up when orders are compared with each other."""
        found = invoices()
        issues = cross_order_duplicates(found)
        for key, more in price_history(found)[0].items():
            issues[key] = issues.get(key, []) + more
        return issues

    def review(order: Order, repeats: dict[str, list[Issue]] | None = None) -> dict[str, Any]:
        files = store.documents(order)
        links = store.links(order.key)
        documents = apply_links([document for _, _, document in files], links)
        found = match(documents) + (across_orders() if repeats is None else repeats).get(order.key, [])
        latest = {entry["issue"]: entry for entry in store.history(order.key)}
        issues: list[dict[str, Any]] = []
        for issue in found:
            made = latest.get(issue.key)
            # A decision only counts while the finding still says what the reviewer saw.
            stale = bool(made and made["seen"] != issue.message)
            issues.append(
                asdict(issue) | {"key": issue.key, "review": None if stale else made, "stale": stale}
            )
        return {
            "key": order.key,
            "po": order.po,
            "supplier": order.supplier,
            "documents": [
                {"id": i, "name": name, "kind": d.kind, "number": d.number, "lines": len(d.items),
                 "supplier": d.supplier}
                for i, name, d in files
            ],
            "lines": [asdict(line) for line in compare(documents)],
            "links": links,
            "issues": issues,
            "open": sum(1 for issue in issues if issue["review"] is None),
            # Money in findings that a person has not approved.
            "at_risk": at_risk(
                [i for i, shown in zip(found, issues, strict=True)
                 if not shown["review"] or shown["review"]["decision"] != "approve"]
            ),
        }

    def reviewed() -> list[dict[str, Any]]:
        repeats = across_orders()
        return [review(order, repeats) for order in store.orders()]

    def known(key: str) -> Order:
        order = store.order(key)
        if not order:
            raise HTTPException(404, "Unknown PO")
        return order

    async def received(file: UploadFile) -> tuple[str, bytes]:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "File is larger than 5 MB")
        return file.filename or "upload.txt", data

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.post("/api/files")
    async def upload(file: UploadFile) -> dict[str, str]:
        name, data = await received(file)
        try:
            document = await run_in_threadpool(store.add, name, data)
        except ExtractError as error:
            raise HTTPException(422, str(error)) from error
        return {"kind": document.kind, "number": document.number, "po": document.po_number}

    @app.post("/api/jobs", status_code=202)
    async def queue(file: UploadFile) -> dict[str, int]:
        """Read in the background, so a slow scan does not hold the request open."""
        job_id = store.enqueue(*await received(file))
        wake.set()
        return {"id": job_id}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: Id) -> dict[str, Any]:
        found = store.job(job_id)
        if not found:
            raise HTTPException(404, "No such job")
        return found

    def stored(file_id: Id) -> tuple[str, bytes]:
        found = store.file(file_id)
        if not found:
            raise HTTPException(404, "No such file")
        return found

    @app.get("/api/files/{file_id}/lines")
    def file_lines(file_id: Id) -> dict[str, Any]:
        return {"lines": pages.lines(*stored(file_id)), "corrections": store.corrections(file_id)}

    @app.get("/api/files/{file_id}/pages/{page}.png")
    def page_picture(file_id: Id, page: Id) -> Response:
        found = pages.picture(*stored(file_id), page)
        if found is None:
            raise HTTPException(404, "No picture for this page")
        return Response(found, media_type="image/png")

    @app.post("/api/files/{file_id}/corrections")
    def correct(file_id: Id, body: Correction, request: Request) -> dict[str, bool]:
        name, data = stored(file_id)
        text = ""
        if body.action != "total":
            text = next((r["text"] for r in pages.lines(name, data)
                         if (r["page"], r["line"]) == (body.page, body.line)), "")
            if not text:
                raise HTTPException(422, "No such line on this file")
        try:
            quantity, price = number(body.quantity), number(body.unit_price)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if body.action == "item" and (quantity is None or not body.description.strip()):
            raise HTTPException(422, "An item needs a description and a quantity")
        if body.action == "ignore":
            store.learn(store.supplier_of(file_id), "ignore", pattern(text), text)
        if body.action == "undo":
            text_now = next((r["text"] for r in pages.lines(name, data)
                             if (r["page"], r["line"]) == (body.page, body.line)), "")
            store.forget(store.supplier_of(file_id), "ignore", pattern(text_now))
        store.correct(
            file_id, body.page, body.line, body.action, sku=body.sku, description=body.description,
            quantity="" if quantity is None else str(quantity),
            unit_price="" if price is None else str(price), text=text,
        )
        detail = f"file {file_id} page {body.page} line {body.line}: {body.quantity} x {body.unit_price}"
        store.record(request.state.who, f"correction: {body.action}", detail)
        return {"saved": True}

    @app.patch("/api/files/{file_id}")
    def set_supplier(file_id: Id, body: Supplier) -> dict[str, bool]:
        if not store.set_supplier(file_id, body.supplier):
            raise HTTPException(404, "No such file")
        return {"saved": True}

    @app.get("/api/files/{file_id}")
    def original(file_id: Id) -> Response:
        found = store.file(file_id)
        if not found:
            raise HTTPException(404, "No such file")
        headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(found[0])}"}
        return Response(found[1], media_type="application/octet-stream", headers=headers)

    @app.delete("/api/files/{file_id}")
    def remove(file_id: Id, request: Request) -> dict[str, bool]:
        # Removing a document removes its findings, so it needs the same authority as approving them.
        if request.state.role != "manager":
            raise HTTPException(403, "Only a manager can remove a document")
        stored_name = stored(file_id)[0]
        store.record(request.state.who, "removed file", f"{file_id} {stored_name}")
        if not store.remove(file_id):
            raise HTTPException(404, "No such file")
        return {"removed": True}

    @app.post("/api/demo")
    def demo() -> dict[str, int]:
        files = sorted(DEMO.glob("*.txt"))
        for path in files:
            store.add(path.name, path.read_bytes())
        return {"loaded": len(files)}

    @app.get("/api/orders")
    def orders() -> list[dict[str, Any]]:
        return reviewed()

    @app.get("/api/suppliers")
    def suppliers() -> list[dict[str, Any]]:
        """What each supplier has billed and how often it needed a second look."""
        rows: dict[str, dict[str, Any]] = {}
        for order in reviewed():
            row = rows.setdefault(supplier_key(order["supplier"]), {
                "supplier": order["supplier"], "orders": 0, "orders_with_findings": 0,
                "open": 0, "at_risk": Decimal(0), "findings": Counter(),
            })
            row["orders"] += 1
            row["orders_with_findings"] += bool(order["issues"])
            row["open"] += order["open"]
            row["at_risk"] += order["at_risk"]
            row["findings"].update(issue["code"] for issue in order["issues"])
        return sorted(rows.values(), key=lambda r: (-r["at_risk"], -r["open"], r["supplier"]))

    @app.get("/api/prices")
    def prices() -> list[dict[str, str]]:
        return price_history(invoices())[1]

    @app.get("/api/learned")
    def learned() -> list[dict[str, str]]:
        return store.learned()

    @app.delete("/api/learned")
    def forget(supplier: str, kind: str, key: str) -> dict[str, bool]:
        store.forget(supplier, kind, key)
        return {"forgotten": True}

    @app.post("/api/orders/{key}/decisions")
    def decide(key: str, body: Decision, request: Request) -> dict[str, Any]:
        order = known(key)
        found = {issue["key"]: issue for issue in review(order)["issues"]}
        if body.issue not in found:
            raise HTTPException(404, "No such issue on this PO")
        issue = found[body.issue]
        too_much = issue["amount"] > approval_limit and request.state.role != "manager"
        if body.decision == "approve" and too_much:
            raise HTTPException(403, f"A manager must approve amounts above {approval_limit}")
        note = body.note
        if request.state.who != "local":
            note = f"{note} [{request.state.who}]".strip()
        store.decide(key, body.issue, body.decision, note, issue["message"])
        store.record(request.state.who, f"{body.decision} finding", f"{key} {body.issue} {body.note}")
        return review(order)

    @app.get("/api/orders/{key}/history")
    def history(key: str) -> list[dict[str, str]]:
        return store.history(key)

    @app.post("/api/orders/{key}/links")
    def link(key: str, body: Link) -> dict[str, Any]:
        order = known(key)
        rows = {line["sku"]: line for line in review(order)["lines"]}
        billed, ordered = rows.get(body.billed_sku), rows.get(body.po_sku)
        if not billed or not billed["billed"] or not ordered or not ordered["ordered"]:
            raise HTTPException(422, "Link a billed item to an ordered item")
        store.link(key, body.billed_sku, body.po_sku)
        store.learn(supplier_key(order.supplier), "alias", body.billed_sku, body.po_sku)
        return review(order)

    @app.delete("/api/orders/{key}/links/{billed_sku:path}")
    def unlink(key: str, billed_sku: str) -> dict[str, Any]:
        order = known(key)
        store.unlink(key, billed_sku)
        store.forget(supplier_key(order.supplier), "alias", billed_sku)
        return review(known(key))

    @app.post("/api/login")
    def login(body: Login, response: Response) -> dict[str, str]:
        name = body.name.strip()
        recent = [t for t in failures.get(name, []) if t > time.monotonic() - 300]
        if len(recent) >= 5:
            raise HTTPException(429, "Too many tries. Wait five minutes.")
        token = store.login(name, body.password)
        if not token:
            failures[name] = [*recent, time.monotonic()]
            raise HTTPException(401, "Wrong name or password")
        failures.pop(name, None)
        response.set_cookie("session", token, httponly=True, samesite="strict", max_age=SESSION_SECONDS)
        return {"name": name}

    @app.post("/api/logout")
    def logout(request: Request, response: Response) -> dict[str, bool]:
        store.logout(request.cookies.get("session", ""))
        response.delete_cookie("session")
        return {"signed_out": True}

    @app.get("/api/me")
    def me(request: Request) -> dict[str, Any]:
        needed = store.has_users()
        user = store.who(request.cookies.get("session", ""))
        return {"sign_in_needed": needed and not user, "name": user[0] if user else "",
                "role": user[1] if user else ""}

    @app.get("/api/audit")
    def audit() -> dict[str, Any]:
        entries, broken = store.audit()
        return {"entries": entries[-200:], "broken_at": broken}

    @app.get("/api/orders/{key}/dispute", response_class=PlainTextResponse)
    def dispute_note(key: str) -> str:
        return dispute.draft(review(known(key)))

    @app.get("/api/export.csv", response_class=PlainTextResponse)
    def export() -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["po", "supplier", "code", "message", "amount", "decision", "note"])
        for order in reviewed():
            for issue in order["issues"]:
                made = issue["review"] or {}
                row = [order["po"], order["supplier"], issue["code"], issue["message"],
                       str(issue["amount"]), made.get("decision", ""), made.get("note", "")]
                # Stop spreadsheet programs from running cell text as a formula.
                risky = ("=", "+", "-", "@", "\t", "\r")
                writer.writerow(["'" + c if c.startswith(risky) else c for c in row])
        return out.getvalue()

    return app
