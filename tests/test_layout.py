import io
import shutil
from decimal import Decimal

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

from opsledger.extract import ExtractError, extract
from opsledger.match import match

XS = (50, 120, 330, 400, 480)
TABLE = [
    ("Code", "Description", "Qty", "Unit Price", "Amount"),
    ("AB-1", "Steel bracket 40 mm", "10", "2.50", "25.00"),
    ("AB-2", "Wall plug", "100", "0.10", "10.00"),
]


def pdf(extra: list[str], table=TABLE) -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(50, 800, "INVOICE")
    page.drawString(50, 780, "Invoice #: INV-77")
    page.drawString(300, 780, "PO Number: PO-9")
    for row, cells in enumerate(table):
        for x, cell in zip(XS, cells, strict=True):
            page.drawString(x, 740 - row * 20, cell)
    for row, text in enumerate(extra):
        page.drawString(330, 640 - row * 20, text)
    page.save()
    return buffer.getvalue()


def test_columns_are_read_by_position():
    document = extract("a.pdf", pdf(["Subtotal $35.00", "Tax 10% $3.50", "Total $38.50"]))
    assert (document.number, document.po_number, document.total) == ("INV-77", "PO-9", Decimal("38.50"))
    assert [(i.sku, i.description, i.quantity, i.unit_price) for i in document.items][0] == (
        "AB-1", "Steel bracket 40 mm", 10, Decimal("2.50"))
    assert len(document.items) == 2 and not document.unread
    assert "TOTAL_MISMATCH" not in {i.code for i in match([document])}


def test_freight_is_flagged():
    document = extract("a.pdf", pdf(["Freight $12.00", "Total $47.00"]))
    codes = {i.code for i in match([document])}
    assert "EXTRA_CHARGE" in codes and "TOTAL_MISMATCH" not in codes


def test_wrong_line_amount_is_flagged():
    table = [TABLE[0], ("AB-1", "Bracket", "10", "2.50", "52.00")]
    assert "LINE_TOTAL" in {i.code for i in match([extract("a.pdf", pdf([], table))])}


def test_pro_forma_is_not_imported():
    with pytest.raises(ExtractError, match="pro forma"):
        extract("a.txt", b"PRO FORMA INVOICE\nInvoice Number: 1\n")


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_scanned_image_is_read():
    image = Image.new("L", (2480, 1200), 255)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=44)
    draw.text((200, 100), "INVOICE", font=font, fill=0)
    draw.text((200, 200), "Invoice Number: INV-5", font=font, fill=0)
    for row, cells in enumerate(TABLE):
        for x, cell in zip((200, 550, 1500, 1750, 2150), cells, strict=True):
            draw.text((x, 400 + row * 100), cell, font=font, fill=0)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    document = extract("scan.png", buffer.getvalue())
    assert [(i.quantity, i.unit_price) for i in document.items] == [
        (10, Decimal("2.50")), (100, Decimal("0.10"))]


def test_tax_registration_number_is_not_a_charge():
    body = b"INVOICE\nInvoice Number: 1\nPO Reference: P-1\nVAT TIN: 29670869006\nAB-1 Bolt 1 2.00\n"
    assert extract("a.txt", body).charges == ()


@pytest.mark.parametrize(
    ("line", "total"),
    [
        ("Paid by courier TOTAL : 1006.96 $", "1006.96"),
        ("SUB TOTAL : 721.36", None),
        ("SUB_TOTAL : 9.00", None),
    ],
)
def test_total_in_the_middle_of_a_row(line, total):
    body = f"INVOICE\nInvoice ID 6Y6M-1\nPO Reference: P-1\n{line}\nAB-1 Bolt 1 2.00\n".encode()
    document = extract("a.txt", body)
    assert document.number == "6Y6M-1"
    assert document.total == (Decimal(total) if total else None)
