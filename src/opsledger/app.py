"""HTTP API and the web screen."""

import csv
import io
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .match import apply_links, at_risk, compare, match
from .reader import ExtractError
from .store import Store

MAX_BYTES = 5 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
DEMO = Path(__file__).parent / "demo"


class Decision(BaseModel):
    issue: str
    decision: Literal["approve", "reject", "query"]
    note: str = Field(default="", max_length=500)


class Link(BaseModel):
    billed_sku: str
    po_sku: str


def create_app(database: Path = Path("opsledger.db")) -> FastAPI:
    app = FastAPI(title="OpsLedger")
    store = Store(database)

    @app.middleware("http")
    async def same_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Another website open in the browser must not be able to change the ledger."""
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        return await call_next(request)

    # Only answer to local names, which blocks DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    def review(po: str) -> dict[str, Any]:
        files = store.documents(po)
        if not files:
            raise HTTPException(404, "Unknown PO")
        links = store.links(po)
        documents = apply_links([document for _, _, document in files], links)
        found = match(documents)
        latest = {entry["issue"]: entry for entry in store.history(po)}
        issues: list[dict[str, Any]] = []
        for issue in found:
            made = latest.get(issue.key)
            # A decision only counts while the finding still says what the reviewer saw.
            stale = bool(made and made["seen"] != issue.message)
            issues.append(
                asdict(issue) | {"key": issue.key, "review": None if stale else made, "stale": stale}
            )
        return {
            "po": po,
            "documents": [
                {"id": i, "name": name, "kind": d.kind, "number": d.number, "lines": len(d.items)}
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

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.post("/api/files")
    async def upload(file: UploadFile) -> dict[str, str]:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "File is larger than 5 MB")
        try:
            document = store.add(file.filename or "upload.txt", data)
        except ExtractError as error:
            raise HTTPException(422, str(error)) from error
        return {"kind": document.kind, "number": document.number, "po": document.po_number}

    @app.get("/api/files/{file_id}")
    def original(file_id: int) -> Response:
        found = store.file(file_id)
        if not found:
            raise HTTPException(404, "No such file")
        headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(found[0])}"}
        return Response(found[1], media_type="application/octet-stream", headers=headers)

    @app.delete("/api/files/{file_id}")
    def remove(file_id: int) -> dict[str, bool]:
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
        return [review(po) for po in store.orders()]

    @app.post("/api/orders/{po}/decisions")
    def decide(po: str, body: Decision) -> dict[str, Any]:
        messages = {issue["key"]: issue["message"] for issue in review(po)["issues"]}
        if body.issue not in messages:
            raise HTTPException(404, "No such issue on this PO")
        store.decide(po, body.issue, body.decision, body.note, messages[body.issue])
        return review(po)

    @app.get("/api/orders/{po}/history")
    def history(po: str) -> list[dict[str, str]]:
        return store.history(po)

    @app.post("/api/orders/{po}/links")
    def link(po: str, body: Link) -> dict[str, Any]:
        rows = {line["sku"]: line for line in review(po)["lines"]}
        billed, ordered = rows.get(body.billed_sku), rows.get(body.po_sku)
        if not billed or not billed["billed"] or not ordered or not ordered["ordered"]:
            raise HTTPException(422, "Link a billed item to an ordered item")
        store.link(po, body.billed_sku, body.po_sku)
        return review(po)

    @app.delete("/api/orders/{po}/links/{billed_sku:path}")
    def unlink(po: str, billed_sku: str) -> dict[str, Any]:
        store.unlink(po, billed_sku)
        return review(po)

    @app.get("/api/export.csv", response_class=PlainTextResponse)
    def export() -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["po", "code", "message", "amount", "decision", "note"])
        for po in store.orders():
            for issue in review(po)["issues"]:
                made = issue["review"] or {}
                row = [po, issue["code"], issue["message"], str(issue["amount"]),
                       made.get("decision", ""), made.get("note", "")]
                # Stop spreadsheet programs from running cell text as a formula.
                writer.writerow(["'" + c if c.startswith(("=", "+", "-", "@")) else c for c in row])
        return out.getvalue()

    return app
