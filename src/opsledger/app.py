"""HTTP API and the single-page review screen."""

import csv
import io
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .extract import ExtractError
from .match import match
from .store import Store

MAX_BYTES = 5 * 1024 * 1024
PAGE = Path(__file__).parent / "static" / "index.html"


class Decision(BaseModel):
    issue: str
    decision: Literal["approve", "reject", "query"]
    note: str = Field(default="", max_length=500)


def create_app(database: Path = Path("opsledger.db")) -> FastAPI:
    app = FastAPI(title="OpsLedger")
    store = Store(database)

    def review(po: str) -> dict[str, Any]:
        documents = store.documents(po)
        if not documents:
            raise HTTPException(404, "Unknown PO")
        made = store.decisions(po)
        issues = [
            {"key": i.key, "code": i.code, "message": i.message, "evidence": i.evidence,
             "review": made.get(i.key)}
            for i in match(documents)
        ]
        open_count = sum(1 for i in issues if i["review"] is None)
        return {"po": po, "documents": [f"{d.kind} {d.number}" for d in documents],
                "issues": issues, "open": open_count}

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return PAGE.read_text(encoding="utf-8")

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

    @app.get("/api/orders")
    def orders() -> list[dict[str, Any]]:
        return [review(po) for po in store.orders()]

    @app.post("/api/orders/{po}/decisions")
    def decide(po: str, body: Decision) -> dict[str, Any]:
        if body.issue not in {issue["key"] for issue in review(po)["issues"]}:
            raise HTTPException(404, "No such issue on this PO")
        store.decide(po, body.issue, body.decision, body.note)
        return review(po)

    @app.get("/api/export.csv", response_class=PlainTextResponse)
    def export() -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["po", "code", "message", "decision", "note"])
        for po in store.orders():
            for issue in review(po)["issues"]:
                made = issue["review"] or {}
                row = [po, issue["code"], issue["message"], made.get("decision", ""), made.get("note", "")]
                # Stop spreadsheet programs from running cell text as a formula.
                writer.writerow(["'" + c if c.startswith(("=", "+", "-", "@")) else c for c in row])
        return out.getvalue()

    return app
