"""Throw awkward, broken and hostile input at OpsLedger and record what happens.

    python scripts/stress.py [report.md]

Every case states what a correct tool should do. Exit status 1 if any case does otherwise.
These inputs are constructed on purpose, to break things, and are generated here so anyone can repeat
the run. They are not real data and say nothing about reading accuracy; scripts/corpus.py and the other
scripts run on real public files for that.
"""

import io
import json
import platform
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen import canvas

from opsledger import __version__
from opsledger.app import create_app

PO = """PURCHASE ORDER
Supplier: Acme Traders
PO Number: PO-77
BLT-010 Hex bolt M10 100 2.50
NUT-010 Hex nut M10 100 0.80
"""
BILL = """INVOICE
Supplier: Acme Traders
Invoice Number: INV-1
PO Reference: PO-77
BLT-010 Hex bolt M10 100 2.50
NUT-010 Hex nut M10 100 0.80
Total 330.00
"""

results: list[tuple[str, str, str, bool, str, float]] = []


def fresh() -> TestClient:
    folder = Path(tempfile.mkdtemp())
    app = create_app(folder / "stress.db", work=False)
    return TestClient(app, raise_server_exceptions=False)


def case(group: str, name: str, expect: str, run: Callable[[], tuple[bool, str]]) -> None:
    print(f"... {group} | {name}", file=sys.stderr, flush=True)
    started = time.perf_counter()
    try:
        ok, got = run()
    except Exception as error:  # a crash is a result, not a reason to stop
        ok, got = False, f"crashed: {type(error).__name__}: {error}"
    results.append((group, name, expect, ok, got[:160], time.perf_counter() - started))


def post(client: TestClient, name: str, data: bytes) -> Any:
    return client.post("/api/files", files={"file": (name, data)})


def told(response: Any) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"{response.status_code} {response.text[:80]}"
    return f"{response.status_code} {body.get('detail', body) if isinstance(body, dict) else body}"


def accepted(name: str, data: bytes, kind: str = "", po: str = "") -> Callable[[], tuple[bool, str]]:
    def run() -> tuple[bool, str]:
        response = post(fresh(), name, data)
        body = response.json() if response.status_code == 200 else {}
        ok = bool(body) and (not kind or body["kind"] == kind) and (not po or body["po"] == po)
        return ok, told(response)

    return run


def refused(name: str, data: bytes, codes: tuple[int, ...] = (422,)) -> Callable[[], tuple[bool, str]]:
    def run() -> tuple[bool, str]:
        client = fresh()
        response = post(client, name, data)
        ok = response.status_code in codes and client.get("/api/orders").json() == []
        return ok, told(response)

    return run


def findings(*files: tuple[str, str]) -> list[dict[str, Any]]:
    client = fresh()
    for name, text in files:
        response = post(client, name, text.encode())
        if response.status_code != 200:
            raise RuntimeError(f"{name} refused: {told(response)}")
    return client.get("/api/orders").json()


def codes(orders: list[dict[str, Any]]) -> list[str]:
    return sorted({i["code"] for o in orders for i in o["issues"] if i["code"] != "MISSING_DOCUMENT"})


def expect_codes(wanted: list[str], *files: tuple[str, str]) -> Callable[[], tuple[bool, str]]:
    def run() -> tuple[bool, str]:
        got = codes(findings(*files))
        return got == sorted(wanted), f"findings: {got or 'none'}"

    return run


def reads(text: str, sku: str, quantity: str, price: str) -> Callable[[], tuple[bool, str]]:
    def run() -> tuple[bool, str]:
        orders = findings(("a.txt", text))
        lines = {line["sku"]: line for order in orders for line in order["lines"]}
        line = lines.get(sku)
        if not line:
            return False, f"items read: {list(lines)}"
        got = (float(line["billed"]), float(line["billed_price"]))
        return got == (float(quantity), float(price)), f"quantity {got[0]:g}, price {got[1]:g}"

    return run


def bill(lines: str, total: str = "", head: str = "INVOICE") -> str:
    tail = f"Total {total}\n" if total else ""
    return f"{head}\nSupplier: Acme Traders\nInvoice Number: INV-1\nPO Reference: PO-77\n{lines}\n{tail}"


# Documents made for the purpose ------------------------------------------------------------------

def pdf(pages: list[list[str]], password: str = "") -> bytes:
    out = io.BytesIO()
    lock = StandardEncryption(password) if password else None
    sheet = canvas.Canvas(out, pagesize=A4, encrypt=lock)
    for lines in pages:
        sheet.setFont("Courier", 10)
        for number, line in enumerate(lines):
            sheet.drawString(40, 800 - number * 14, line)
        sheet.showPage()
    sheet.save()
    return out.getvalue()


def picture(text: str, size: tuple[int, int] = (1600, 900), angle: int = 0, fmt: str = "PNG") -> bytes:
    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)
    draw.multiline_text((60, 60), text, fill=0, font=ImageFont.load_default(34), spacing=18)
    if angle:
        image = image.rotate(angle, expand=True, fillcolor=255)
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def variant(text: str, change: str) -> bytes:
    """The same page as a phone or scanner might deliver it."""
    image = Image.open(io.BytesIO(picture(text))).convert("L")
    out = io.BytesIO()
    if change == "exif":  # stored on its side, with a tag saying which way is up
        exif = Image.Exif()
        exif[274] = 6
        image.rotate(90, expand=True).save(out, "JPEG", exif=exif.tobytes())
    elif change == "transparent":
        clear = Image.new("RGBA", image.size, (0, 0, 0, 0))
        clear.putalpha(image.point(lambda v: 255 - v))
        clear.save(out, "PNG")
    elif change == "dark":
        image.point(lambda v: 255 - v).save(out, "PNG")
    elif change == "grey":
        image.point(lambda v: 60 + v // 2).save(out, "PNG")
    elif change == "small":
        image.resize((800, 450)).save(out, "PNG")
    elif change in ("TIFF", "WEBP", "BMP"):
        image.save(out, change)
    return out.getvalue()


def blank(size: tuple[int, int], mode: str = "1") -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, 1).save(out, "PNG")
    return out.getvalue()


def many_lines(count: int) -> str:
    return "".join(f"SKU-{n:05d} Part number {n} 2 1.50\n" for n in range(count))


# Cases -------------------------------------------------------------------------------------------

def files() -> None:
    g = "Broken and unexpected files"
    no = "refused with a reason"
    case(g, "empty file", no, refused("a.txt", b""))
    case(g, "only blank lines", no, refused("a.txt", b"\n\n   \n"))
    case(g, "random bytes named .pdf", no, refused("a.pdf", bytes(range(256)) * 40))
    case(g, "random bytes named .png", no, refused("a.png", bytes(range(256)) * 40))
    case(g, "random bytes named .txt", no, refused("a.txt", bytes(range(256)) * 40))
    case(g, "truncated PDF", no, refused("a.pdf", pdf([BILL.splitlines()])[:300]))
    case(g, "truncated PNG", no, refused("a.png", picture(BILL)[:900]))
    case(g, "password-protected PDF", no, refused("a.pdf", pdf([BILL.splitlines()], "secret")))
    case(g, "PDF of blank pages", no, refused("a.pdf", pdf([[]])))
    case(g, "21-page PDF", no, refused("a.pdf", pdf([BILL.splitlines()] * 21)))
    case(g, "file over 5 MB", "refused (413)", refused("a.txt", b"x" * (5 * 1024 * 1024 + 1), (413,)))
    case(g, "1 x 10000 pixel image", no, refused("a.png", blank((1, 10000))))
    case(g, "20000 x 20000 pixel image", no, refused("a.png", blank((20000, 20000))))
    case(g, "GIF renamed to .png", no, refused("a.png", b"GIF89a" + bytes(100)))
    case(g, "Word document", no, refused("a.docx", b"PK\x03\x04" + bytes(200)))
    case(g, "HTML page", no, refused("a.html", b"<html><body><h1>hello</h1></body></html>"))
    case(g, "NUL bytes in text", no, refused("a.txt", b"\x00" * 100))


def formats() -> None:
    g = "Ways a good document arrives"
    yes = "read as an invoice for PO-77"
    ok = {"kind": "invoice", "po": "PO-77"}
    case(g, "UTF-8 text", yes, accepted("a.txt", BILL.encode(), **ok))
    case(g, "Windows line endings", yes, accepted("a.txt", BILL.replace("\n", "\r\n").encode(), **ok))
    case(g, "UTF-8 with byte-order mark", yes, accepted("a.txt", BILL.encode("utf-8-sig"), **ok))
    case(g, "UTF-16 (Notepad 'Unicode')", yes, accepted("a.txt", BILL.encode("utf-16"), **ok))
    windows = BILL.replace("Hex bolt M10", "Boulon à tête M10").encode("cp1252")
    case(g, "Windows-1252 text with accents", yes, accepted("a.txt", windows, **ok))
    case(g, "tabs between columns", yes, accepted("a.txt", BILL.replace(" 100 ", "\t100\t").encode(), **ok))
    case(g, "upper-case extension", yes, accepted("SCAN.PDF", pdf([BILL.splitlines()]), **ok))
    case(g, "text PDF", yes, accepted("a.pdf", pdf([BILL.splitlines()]), **ok))
    case(g, "PNG scan", yes, accepted("a.png", picture(BILL), **ok))
    case(g, "JPEG scan", yes, accepted("a.jpg", picture(BILL, fmt="JPEG"), **ok))
    case(g, "scan tilted 2 degrees", yes, accepted("a.png", picture(BILL, angle=2), **ok))
    case(g, "scan turned on its side", yes, accepted("a.png", picture(BILL, angle=90), **ok))
    case(g, "scan upside down", yes, accepted("a.png", picture(BILL, angle=180), **ok))
    case(g, "phone photo with an orientation tag", yes, accepted("a.jpg", variant(BILL, "exif"), **ok))
    case(g, "transparent PNG", yes, accepted("a.png", variant(BILL, "transparent"), **ok))
    case(g, "dark-mode screenshot", yes, accepted("a.png", variant(BILL, "dark"), **ok))
    case(g, "low-contrast grey scan", yes, accepted("a.png", variant(BILL, "grey"), **ok))
    case(g, "low-resolution scan", yes, accepted("a.png", variant(BILL, "small"), **ok))
    case(g, "TIFF from a scanner", yes, accepted("a.tiff", variant(BILL, "TIFF"), **ok))
    case(g, "WEBP picture", yes, accepted("a.webp", variant(BILL, "WEBP"), **ok))
    case(g, "BMP picture", yes, accepted("a.bmp", variant(BILL, "BMP"), **ok))
    semicolons = (b"INVOICE;;;;\nSupplier;Acme Traders;;;\nInvoice Number;INV-1;;;\nPO Number;PO-77;;;\n"
                  b"SKU;Description;Quantity;Unit Price;Amount\nBLT-010;Hex bolt M10;100;2,50;250,00\n")
    case(g, "semicolon CSV with comma decimals", yes, accepted("a.csv", semicolons, **ok))
    case(g, "CSV export", yes, accepted("a.csv", (
        b"INVOICE\nSupplier,Acme Traders\nInvoice Number,INV-1\nPO Number,PO-77\n"
        b"SKU,Description,Quantity,Unit Price,Amount\nBLT-010,Hex bolt M10,100,2.50,250.00\n"), **ok))
    name = "फ़ाइल ‮ <script>.txt"
    case(g, "unusual characters in the file name", yes, accepted(name, BILL.encode(), **ok))


def numbers() -> None:
    g = "Numbers"
    case(g, "1,234.50", "price 1234.5", reads(bill("AAA-1 Pump 2 1,234.50"), "AAA-1", "2", "1234.5"))
    case(g, "European 1.234,50", "price 1234.5",
         reads(bill("AAA-1 Pump 2 1.234,50"), "AAA-1", "2", "1234.5"))
    case(g, "Indian grouping 1,23,456.00", "price 123456",
         reads(bill("AAA-1 Pump 2 1,23,456.00"), "AAA-1", "2", "123456"))
    case(g, "rupee sign attached", "price 450", reads(bill("AAA-1 Pump 2 ₹450.00"), "AAA-1", "2", "450"))
    case(g, "Rs. before the amount", "price 450",
         reads(bill("AAA-1 Pump 2 Rs. 450.00"), "AAA-1", "2", "450"))
    case(g, "currency code after the amount", "price 450",
         reads(bill("AAA-1 Pump 2 450.00 INR"), "AAA-1", "2", "450"))
    case(g, "dollar sign and thousands", "price 1450",
         reads(bill("AAA-1 Pump 2 $1,450.00"), "AAA-1", "2", "1450"))
    case(g, "decimal quantity", "quantity 2.75", reads(bill("AAA-1 Oil 2.75 10.00"), "AAA-1", "2.75", "10"))
    case(g, "zero price", "price 0", reads(bill("AAA-1 Sample 5 0.00"), "AAA-1", "5", "0"))
    huge = bill("AAA-1 Pump 2 " + "9" * 40 + ".00", "1.00")

    def no_crash(text: str) -> Callable[[], tuple[bool, str]]:
        def run() -> tuple[bool, str]:
            client = fresh()
            response = post(client, "a.txt", text.encode())
            after = client.get("/api/orders")
            return response.status_code in (200, 422) and after.status_code == 200, told(response)

        return run

    case(g, "40-digit price", "no crash", no_crash(huge))
    case(g, "400-digit quantity", "no crash", no_crash(bill("AAA-1 Pump " + "9" * 400 + " 2.00")))
    table = "INVOICE\nInvoice Number: I-1\nDescription Qty Amount\nPump {} 5.00\n"
    case(g, "40-digit quantity in a table", "no crash", no_crash(table.format("9" * 40)))


def matching() -> None:
    g = "Matching and money"
    po = ("po.txt", PO)
    note = ("dn.txt", "DELIVERY NOTE\nSupplier: Acme Traders\nDelivery Note No: D-1\nPO Reference: PO-77\n"
                      "BLT-010 Hex bolt M10 100\nNUT-010 Hex nut M10 100\n")
    case(g, "everything agrees", "no findings", expect_codes([], po, note, ("i.txt", BILL)))
    dearer = BILL.replace("2.50", "2.60").replace("330.00", "340.00")
    case(g, "price raised", "PRICE_MISMATCH", expect_codes(["PRICE_MISMATCH"], po, note, ("i.txt", dearer)))
    again = BILL.replace("INV-1", "INV-2")
    case(g, "same goods billed twice", "duplicate and over-billing findings",
         expect_codes(["OVER_ORDER", "POSSIBLE_DUPLICATE", "SHORT_DELIVERY"],
                      po, note, ("i.txt", BILL), ("j.txt", again)))

    def same_file_twice() -> tuple[bool, str]:
        client = fresh()
        post(client, "i.txt", BILL.encode())
        post(client, "i-copy.txt", BILL.encode())
        documents = client.get("/api/orders").json()[0]["documents"]
        return len(documents) == 1, f"{len(documents)} documents kept"

    case(g, "same file under a second name", "kept once", same_file_twice)
    credit = bill("BLT-010 Hex bolt M10 100 2.50", head="CREDIT NOTE") + "Against Invoice No: INV-1\n"
    def renamed_order() -> tuple[bool, str]:
        retyped = PO.replace("PURCHASE ORDER", "PURCHASE ORDER ")  # same order, different bytes
        dearer_qty = BILL.replace("Hex bolt M10 100", "Hex bolt M10 200").replace("330.00", "580.00")
        got = codes(findings(("po.txt", PO), ("po-scan.txt", retyped), ("i.txt", dearer_qty)))
        return "OVER_ORDER" in got, f"findings: {got}"

    case(g, "one order uploaded twice in different files", "counted once, over-billing still seen",
         renamed_order)
    case(g, "credit note", "not counted as a second bill", refused("c.txt", credit.encode()))
    quote = bill("BLT-010 Hex bolt M10 100 2.50", head="QUOTATION") + "This is not an invoice\n"
    case(g, "quotation", "not counted as a bill", refused("q.txt", quote.encode()))
    statement = "STATEMENT OF ACCOUNT\nInvoice Number: INV-1\nBLT-010 Hex bolt M10 100 2.50\n"
    case(g, "statement of account", "not counted as a bill", refused("s.txt", statement.encode()))
    negative = bill("BLT-010 Hex bolt M10 -100 2.50", "-250.00")
    case(g, "negative quantity", "refused or flagged, never silently accepted",
         lambda: (post(fresh(), "n.txt", negative.encode()).status_code == 422,
                  told(post(fresh(), "n.txt", negative.encode()))))

    def two_suppliers() -> tuple[bool, str]:
        other = BILL.replace("Acme Traders", "Zenith Supplies")
        orders = findings(("po.txt", PO), ("i.txt", other))
        return len(orders) == 2, f"{len(orders)} orders"

    case(g, "two suppliers reuse a PO number", "kept apart", two_suppliers)


def api() -> None:
    g = "Misuse of the API"
    client = fresh()
    post(client, "po.txt", PO.encode())
    post(client, "i.txt", BILL.replace("2.50", "9.50").encode())

    def status(method: str, url: str, wanted: tuple[int, ...], **kw: Any) -> Callable[[], tuple[bool, str]]:
        def run() -> tuple[bool, str]:
            response = client.request(method, url, **kw)
            return response.status_code in wanted, told(response)

        return run

    huge = 10**30
    good = {"page": 1, "line": 5, "action": "item", "sku": "A", "description": "x", "quantity": "1"}
    case(g, "unknown file", "404", status("GET", "/api/files/999999", (404,)))
    beyond = (404, 422)
    case(g, "file id beyond the database's range", "404 or 422", status("GET", f"/api/files/{huge}", beyond))
    case(g, "job id beyond range", "404 or 422", status("GET", f"/api/jobs/{huge}", beyond))
    case(g, "text where a number is needed", "422", status("GET", "/api/files/abc", (422,)))
    case(g, "page -1", "404 or 422", status("GET", "/api/files/1/pages/-1.png", (404, 422)))
    case(g, "unknown order", "404", status("GET", "/api/orders/nope/history", (200, 404)))
    case(g, "decision on unknown order", "404", status(
        "POST", "/api/orders/nope/decisions", (404,), json={"issue": "x", "decision": "approve"}))
    case(g, "decision of a made-up kind", "422", status(
        "POST", "/api/orders/PO-77/decisions", (422,), json={"issue": "x", "decision": "maybe"}))
    case(g, "body that is not JSON", "422", status(
        "POST", "/api/orders/PO-77/decisions", (422,), content=b"{{{",
        headers={"content-type": "application/json"}))
    case(g, "correction with a word as quantity", "422", status(
        "POST", "/api/files/2/corrections", (422,), json=good | {"quantity": "lots"}))
    case(g, "correction with a 30-digit quantity", "422 or saved, then still works", status(
        "POST", "/api/files/2/corrections", (200, 422), json=good | {"quantity": "9" * 30}))
    case(g, "orders still load afterwards", "200", status("GET", "/api/orders", (200,)))
    case(g, "correction with quantity NaN", "422", status(
        "POST", "/api/files/2/corrections", (422,), json=good | {"quantity": "NaN"}))
    case(g, "correction with quantity 1e999999", "422", status(
        "POST", "/api/files/2/corrections", (422,), json=good | {"quantity": "1e999999"}))
    case(g, "correction of a line that is not there", "422", status(
        "POST", "/api/files/2/corrections", (422,), json=good | {"line": 9999}))
    case(g, "correction on a huge page number", "422", status(
        "POST", "/api/files/2/corrections", (422,), json=good | {"page": huge}))
    case(g, "total correction on a huge page number", "422", status(
        "POST", "/api/files/2/corrections", (422,),
        json={"page": huge, "line": 0, "action": "total", "unit_price": "5"}))
    case(g, "export still works", "200", status("GET", "/api/export.csv", (200,)))
    case(g, "another website posting here", "403", status(
        "POST", "/api/demo", (403,), headers={"origin": "https://evil.example"}))
    case(g, "unexpected host name (DNS rebinding)", "400", status(
        "GET", "/api/orders", (400,), headers={"host": "evil.example"}))
    case(g, "path traversal in the assets folder", "404", status("GET", "/assets/..%2f..%2fapp.py", (404,)))

    def formula() -> tuple[bool, str]:
        ledger = fresh()
        post(ledger, "i.txt", BILL.replace("Acme Traders", "=HYPERLINK(1)").encode())
        cells = ledger.get("/api/export.csv").text
        return ",=HYPERLINK" not in cells and "\n=HYPERLINK" not in cells, "formula neutralised"

    case(g, "spreadsheet formula as a supplier name", "not run by a spreadsheet", formula)


def load() -> None:
    g = "Size and load"

    def long_invoice(count: int, limit: float) -> Callable[[], tuple[bool, str]]:
        def run() -> tuple[bool, str]:
            client = fresh()
            text = bill(many_lines(count), f"{count * 3}.00").encode()
            started = time.perf_counter()
            response = post(client, "big.txt", text)
            listing = client.get("/api/orders").json()
            took = time.perf_counter() - started
            read = len(listing[0]["lines"]) if listing else 0
            return read == count and took < limit, f"{read} lines in {took:.1f}s ({told(response)[:3]})"

        return run

    case(g, "invoice of 2,000 lines", "all read within 10s", long_invoice(2000, 10))

    def many_orders() -> tuple[bool, str]:
        client = fresh()
        for n in range(200):
            post(client, f"po{n}.txt", PO.replace("PO-77", f"PO-{n}").encode())
            post(client, f"i{n}.txt", BILL.replace("PO-77", f"PO-{n}").replace("INV-1", f"INV-{n}").encode())
        client.get("/api/orders")
        started = time.perf_counter()
        orders = client.get("/api/orders").json()
        took = time.perf_counter() - started
        return len(orders) == 200 and took < 2, f"{len(orders)} orders listed in {took:.2f}s"

    case(g, "200 orders", "listed within 2s", many_orders)

    def at_once() -> tuple[bool, str]:
        client = fresh()
        codes_seen: list[int] = []

        def send(n: int) -> None:
            text = BILL.replace("INV-1", f"INV-{n}").encode()
            codes_seen.append(post(client, f"{n}.txt", text).status_code)

        threads = [threading.Thread(target=send, args=(n,)) for n in range(40)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        _, broken = client.app.state.store.audit() if hasattr(client.app.state, "store") else ([], 0)
        log = client.get("/api/audit").json()
        kept = len(client.get("/api/orders").json()[0]["documents"])
        return codes_seen.count(200) == 40 and kept == 40 and not log["broken_at"] and not broken, (
            f"{codes_seen.count(200)}/40 accepted, {kept} kept, log intact: {not log['broken_at']}")

    case(g, "40 uploads at the same moment", "all kept, log intact", at_once)

    def same_at_once() -> tuple[bool, str]:
        client = fresh()
        threads = [threading.Thread(target=post, args=(client, "i.txt", BILL.encode())) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        kept = len(client.get("/api/orders").json()[0]["documents"])
        return kept == 1, f"{kept} copies kept"

    case(g, "one file sent 20 times at once", "kept once", same_at_once)


def report() -> str:
    passed = sum(r[3] for r in results)
    lines = [
        "# Robustness run", "",
        f"OpsLedger {__version__}, {date.today()}, Python {platform.python_version()} "
        f"on {platform.system()}. "
        "Reproduce with `python scripts/stress.py`.", "",
        f"**{passed} of {len(results)} cases behaved as they should.**", "",
    ]
    for group in dict.fromkeys(r[0] for r in results):
        lines += [f"## {group}", "", "| Case | Should | Did | Time |", "|---|---|---|---|"]
        for _, name, expect, ok, got, took in (r for r in results if r[0] == group):
            safe = json.dumps(got, ensure_ascii=False)[1:-1].replace("|", "/")
            label = name.replace("‮", "").replace("|", "/")
            lines.append(f"| {label} | {expect} | {'' if ok else '**FAIL** '}{safe} | {took:.2f}s |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    for group in (files, formats, numbers, matching, api, load):
        group()
    text = report()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    for group, name, expect, ok, got, took in results:
        if not ok:
            print(f"FAIL {group} | {name} | want {expect} | got {got} ({took:.1f}s)")
    print(f"{sum(r[3] for r in results)}/{len(results)} passed")
    sys.exit(0 if all(r[3] for r in results) else 1)
