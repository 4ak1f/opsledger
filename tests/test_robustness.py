"""Inputs that broke OpsLedger when it was stressed (scripts/stress.py). Each failed before its fix."""

import io
import shutil
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from opsledger import isolate
from opsledger.app import create_app
from opsledger.extract import extract
from opsledger.match import match
from opsledger.reader import MAX_SCALED_PIXELS, ExtractError, pictures, resolution, scaled, upright
from opsledger.store import FILES, Store

PO = """PURCHASE ORDER
Supplier: Acme Traders
PO Number: PO-77
BLT-010 Hex bolt M10 100 2.50
"""
BILL = """INVOICE
Supplier: Acme Traders
Invoice Number: INV-1
PO Reference: PO-77
BLT-010 Hex bolt M10 100 2.50
Total 250.00
"""


needs_ocr = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")


def page() -> Image.Image:
    image = Image.new("L", (1600, 900), 255)
    draw = ImageDraw.Draw(image)
    draw.multiline_text((60, 60), BILL, fill=0, font=ImageFont.load_default(34), spacing=18)
    return image


def saved(image: Image.Image, fmt: str, **options: object) -> bytes:
    out = io.BytesIO()
    image.save(out, fmt, **options)
    return out.getvalue()


def bill_is_read(name: str, data: bytes) -> None:
    document = extract(name, data)
    assert (document.kind, document.number, document.po_number) == ("invoice", "INV-1", "PO-77")
    assert [(float(i.quantity), float(i.unit_price or 0)) for i in document.items] == [(100, 2.5)]


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "t.db", work=False), raise_server_exceptions=False)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1252"])
def test_text_in_common_windows_encodings(encoding):
    bill_is_read("a.txt", BILL.replace("Acme", "Acmé").encode(encoding))


def test_random_bytes_are_still_refused():
    with pytest.raises(ExtractError):
        extract("a.txt", bytes(range(256)) * 20)


@pytest.mark.parametrize("separator,price,amount", [(",", "2.50", "250.00"), (";", "2,50", "250,00")])
def test_csv_export(separator, price, amount):
    rows = [["INVOICE"], ["Supplier", "Acme Traders"], ["Invoice Number", "INV-1"], ["PO Number", "PO-77"],
            ["SKU", "Description", "Quantity", "Unit Price", "Amount"],
            ["BLT-010", "Hex bolt M10", "100", price, amount]]
    bill_is_read("a.csv", "\n".join(separator.join(r) for r in rows).encode())


@needs_ocr
@pytest.mark.parametrize("fmt,name", [("TIFF", "a.tiff"), ("WEBP", "a.webp"), ("BMP", "a.bmp")])
def test_other_picture_formats(fmt, name):
    bill_is_read(name, saved(page(), fmt))


@needs_ocr
def test_phone_photo_stored_sideways_with_an_orientation_tag():
    exif = Image.Exif()
    exif[274] = 6
    bill_is_read("a.jpg", saved(page().rotate(90, expand=True), "JPEG", exif=exif.tobytes()))


@needs_ocr
def test_transparent_background():
    image = page()
    clear = Image.new("RGBA", image.size, (0, 0, 0, 0))
    clear.putalpha(image.point(lambda v: 255 - v))
    bill_is_read("a.png", saved(clear, "PNG"))


@needs_ocr
@pytest.mark.parametrize("angle", [90, 180, 270])
def test_scan_fed_in_the_wrong_way_round(angle):
    bill_is_read("a.png", saved(page().rotate(angle, expand=True), "PNG"))


@needs_ocr
def test_every_page_of_a_tiff_is_read():
    first, second = page(), Image.new("L", (1600, 900), 255)
    ImageDraw.Draw(second).text((60, 60), "NUT-010 Hex nut M10 10 1.00", fill=0,
                                font=ImageFont.load_default(34))
    data = saved(first, "TIFF", save_all=True, append_images=[second])
    assert len(extract("a.tiff", data).items) == 2


@pytest.mark.parametrize("size", [(1, 10000), (12000, 12000)])
def test_pictures_that_would_exhaust_memory_are_refused(size):
    with pytest.raises(ExtractError):
        extract("a.png", saved(Image.new("1", size, 1), "PNG"))


@pytest.mark.parametrize("written,value", [
    ("₹450.00", 450), ("Rs. 450.00", 450), ("450.00 INR", 450), ("$1,450.00", 1450),
])
def test_price_written_with_its_currency(written, value):
    document = extract("a.txt", BILL.replace("2.50\nTotal 250.00", written).encode())
    assert float(document.items[0].unit_price or 0) == value
    assert document.items[0].description == "Hex bolt M10"


def test_a_number_too_large_to_be_money_is_refused(client):
    data = BILL.replace("2.50", "9" * 40 + ".00").encode()
    assert client.post("/api/files", files={"file": ("a.txt", data)}).status_code == 422
    assert client.get("/api/orders").status_code == 200


@pytest.mark.parametrize("heading", ["CREDIT NOTE", "QUOTATION", "STATEMENT OF ACCOUNT", "Debit Note",
                                     "Estimate No: 14"])
def test_documents_that_are_not_bills_are_not_counted(heading):
    text = BILL.replace("INVOICE\n", f"{heading}\n").replace("Invoice Number", "Document No")
    with pytest.raises(ExtractError, match="not a bill|not imported|not matched"):
        extract("a.txt", (text + "See invoice INV-1\n").encode())


def test_the_same_file_under_another_name_is_kept_once(client):
    for name in ("i.txt", "i-copy.txt"):
        assert client.post("/api/files", files={"file": (name, BILL.encode())}).status_code == 200
    assert len(client.get("/api/orders").json()[0]["documents"]) == 1


def test_a_purchase_order_uploaded_twice_is_counted_once():
    po = extract("po.txt", PO.encode())
    double = extract("i.txt", BILL.replace(" 100 2.50", " 200 2.50").replace("250.00", "500.00").encode())
    codes = {issue.code for issue in match([po, po, double])}
    assert {"OVER_ORDER", "DUPLICATE_COPY"} <= codes


def test_a_revised_order_replaces_the_older_version():
    old = extract("po.txt", PO.encode())
    new = extract("po2.txt", PO.replace(" 100 2.50", " 150 2.50").encode())
    bill = extract("i.txt", BILL.replace(" 100 2.50", " 150 2.50").replace("250.00", "375.00").encode())
    codes = {issue.code for issue in match([old, new, bill])}
    assert "CHANGED_COPY" in codes and "OVER_ORDER" not in codes


@pytest.mark.parametrize("url", ["/api/files/" + "9" * 30, "/api/jobs/" + "9" * 30])
def test_ids_beyond_the_database_range(client, url):
    assert client.get(url).status_code in (404, 422)


def test_correction_on_an_impossible_page_number(client):
    client.post("/api/files", files={"file": ("i.txt", BILL.encode())})
    body = {"page": 10**30, "line": 0, "action": "total", "unit_price": "5"}
    assert client.post("/api/files/1/corrections", json=body).status_code == 422


REAL = Path(__file__).parent / "data" / "pdfjs"


@pytest.mark.parametrize("name", ["jpx_numcomps.pdf", "tiling-pattern-tiny-steps.pdf"])
def test_real_pdfs_that_crashed_or_hung_the_reader_are_refused(name, monkeypatch, client):
    monkeypatch.setattr(isolate, "SECONDS", 8)
    response = client.post("/api/files", files={"file": (name, (REAL / name).read_bytes())})
    assert response.status_code == 422
    assert client.get("/api/orders").status_code == 200
    # The next file is read as usual.
    assert client.post("/api/files", files={"file": ("i.txt", BILL.encode())}).status_code == 200


def test_a_page_of_enormous_size_is_rendered_small_enough():
    assert resolution(595, 842) == 300
    big = resolution(14400, 14400)  # 200 inches square, the largest a PDF page may be
    assert (14400 * big / 72) ** 2 <= MAX_SCALED_PIXELS


def test_a_barcode_number_is_not_money_and_does_not_block_the_invoice():
    text = BILL.replace("Total 250.00", "GLN 4304171000002\nTotal 250.00\nBank 99999999800010")
    bill_is_read("a.txt", text.encode())


def test_indian_digit_grouping_in_a_total():
    text = BILL.replace(" 100 2.50", " 2 61,728.00").replace("250.00", "₹1,23,456.00")
    assert extract("a.txt", text.encode()).total == 123456


EINVOICES = Path(__file__).parent / "data" / "zugferd"


@pytest.mark.parametrize("name,number,total", [
    ("EN16931_Einfach.pdf", "471102", "529.87"),
    ("ZUGFeRD_1p0_BASIC_Einfach.pdf", "471102", "235.62"),
])
def test_published_german_e_invoices(name, number, total):
    document = extract(name, (EINVOICES / name).read_bytes())
    assert (document.number, str(document.total)) == (number, total)
    assert document.items


# The next lines are copied from invoices in ZUGFeRD/corpus that were read wrongly.

def read(*lines: str):
    return extract("a.txt", "\n".join(lines).encode())


def test_a_delivery_note_number_is_not_taken_as_the_invoice_number():
    document = read("RECHNUNG", "Lieferschein-Nr : L87654321012345", "Beleg-Nr : RK21012345",
                    "AAA-1 Pumpe 2 3,00")
    assert document.number == "RK21012345"


@pytest.mark.parametrize("line,number", [
    ("Schlussrechnung Bau (877) Nr. 181301674 vom 25.04.2018", "181301674"),
    ("Rechnung des Versicherers (575) Nr. 00.123.456.7-2018-1 vom 11.03.2018", "00.123.456.7-2018-1"),
    ("Handelsrechnung (380) Nr. 4 71102 vom 05.03.2018", "471102"),
])
def test_invoice_numbers_as_german_e_invoices_print_them(line, number):
    assert read(line, "AAA-1 Pumpe 2 3,00").number == number


@pytest.mark.parametrize("heading", ["Rechnungskorrektur Nr. RK21012345 vom 16.09.2018", "AVOIR"])
def test_german_and_french_credit_notes_are_not_counted(heading):
    with pytest.raises(ExtractError, match="credit"):
        read(heading, "Facture n° FA-1", "Rechnung Nr. 5", "AAA-1 Pumpe 2 3,00")


def test_the_amount_due_wins_over_the_net_and_tax_totals():
    document = read("Invoice # RE-20190610/507 issued at 2019-06-10", "AAA-1 Pump 1 496.00",
                    "Net total: 496.00 €", "VAT total: 75.04 €", "Due payable: 571.04 €")
    assert str(document.total) == "571.04"


def test_a_delivery_note_headed_in_german_is_still_one():
    assert read("LIEFERSCHEIN", "Lieferschein-Nr : L-9", "AAA-1 Pumpe 2").kind == "delivery"


@needs_ocr
def test_a_real_upright_receipt_is_not_turned():
    path = Path(__file__).parent / "data" / "sroie" / "004.jpg"
    image = scaled(pictures(path.name, path.read_bytes())[0])
    assert upright(image).tobytes() == image.tobytes()


def test_one_file_sent_many_times_at_once_is_kept_once(tmp_path, monkeypatch):
    """CI caught six copies: the look for an existing copy and the saving of one were separate steps."""
    store = Store(tmp_path / "t.db")
    look = store._all

    def slow_look(query):
        found = look(query)
        time.sleep(0.05)  # widen the gap that a busy machine opens by chance
        return found

    monkeypatch.setattr(store, "_all", slow_look)
    threads = [threading.Thread(target=store.add, args=("i.txt", BILL.encode())) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(look(select(FILES.c.id))) == 1
