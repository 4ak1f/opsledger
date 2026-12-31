import io
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from opsledger.app import create_app
from opsledger.extract import ExtractError, extract
from opsledger.match import match

EXAMPLES = Path(__file__).parent.parent / "examples"


def docs():
    return [extract(f"{n}.txt", (EXAMPLES / f"{n}.txt").read_bytes()) for n in ("po", "delivery", "invoice")]


def test_example_finds_exactly_the_planted_problems():
    assert {i.key for i in match(docs())} == {
        "SHORT_DELIVERY:BLT-010", "PRICE_MISMATCH:NUT-010", "NOT_ORDERED:WSH-010"}


def test_every_issue_cites_a_source_line():
    assert all("line" in " ".join(i.evidence) for i in match(docs()))


def test_price_tolerance_is_inclusive():
    issues = match(docs(), price_tolerance=Decimal("0.15"))
    assert "PRICE_MISMATCH:NUT-010" not in {i.key for i in issues}


def test_pdf_is_read_with_page_evidence():
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for row, text in enumerate(["PURCHASE ORDER", "PO Number: PO-7", "ABC-1 Widget 3 1,200.00"]):
        pdf.drawString(50, 800 - row * 20, text)
    pdf.save()
    item = extract("po.pdf", buffer.getvalue()).items[0]
    assert (item.unit_price, item.evidence.page) == (Decimal("1200.00"), 1)


@pytest.mark.parametrize("data", [b"hello", b"INVOICE\nInvoice Number: 1\nPO Reference: P\n", b"\xff\xfe"])
def test_unreadable_documents_are_rejected_not_guessed(data):
    with pytest.raises(ExtractError):
        extract("x.txt", data)


def test_upload_review_and_export(tmp_path):
    client = TestClient(create_app(tmp_path / "t.db"))
    for name in ("po", "delivery", "invoice"):
        data = (EXAMPLES / f"{name}.txt").read_bytes()
        assert client.post("/api/files", files={"file": (f"{name}.txt", data)}).status_code == 200
    assert client.get("/api/orders").json()[0]["open"] == 3
    body = {"issue": "NOT_ORDERED:WSH-010", "decision": "reject", "note": "=HYPERLINK(1)"}
    assert client.post("/api/orders/PO-1001/decisions", json=body).json()["open"] == 2
    assert "'=HYPERLINK(1)" in client.get("/api/export.csv").text
    assert client.post("/api/orders/PO-1001/decisions", json=body | {"issue": "x"}).status_code == 404


def read(body: str, kind: str = "INVOICE"):
    header = f"{kind}\nDocument No: D-1\nPO Reference: P-1\n"
    return extract("d.txt", (header + body).encode())


def codes(*documents) -> list[str]:
    return [i.code for i in match(list(documents))]


def test_unfamiliar_line_is_reported_not_skipped():
    document = read("A-100 Bolt 1 2.00\nFreight charge USD 45\n")
    assert [u.text for u in document.unread] == ["Freight charge USD 45"]
    assert "UNREAD_LINE" in codes(document)


def test_ambiguous_delivery_quantity_is_not_guessed():
    document = read("A-100 Bolt 1\nB-200 Nut 100 2.5\n", "DELIVERY NOTE")
    assert [i.sku for i in document.items] == ["A-100"]
    assert len(document.unread) == 1


def test_thousands_separator_in_quantity():
    assert read("A-100 Bolt 1,500 0.10\n").items[0].quantity == Decimal(1500)


def test_total_is_checked():
    assert "TOTAL_MISMATCH" not in codes(read("A-100 Bolt 3 0.35\nTotal: 1.05\n"))
    assert "TOTAL_MISMATCH" in codes(read("A-100 Bolt 3 0.35\nTotal: 10.50\n"))
