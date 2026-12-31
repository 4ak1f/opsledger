"""Read business documents into typed records, keeping where each value came from."""

import re
from dataclasses import replace
from decimal import Decimal

from .money import amounts, to_decimal
from .reader import ExtractError, Row, read_rows
from .records import Charge, Document, Evidence, Item
from .table import Column, header, item, split

__all__ = ["Document", "Evidence", "ExtractError", "Item", "extract"]

LINE_RE = re.compile(
    r"^(?P<sku>[A-Z0-9][A-Z0-9-]{2,})\s+(?P<desc>.+?)\s+(?P<qty>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s+(?P<price>\d[\d,]*\.\d{2}))?$"
)
REFERENCE = r"([A-Z0-9_/-]*\d[A-Z0-9_/-]*)"
PO_RE = re.compile(
    rf"\b(?:po reference|po number|po no\.?|po #|customer po|purchase order(?: number| no\.?| #)?)"
    rf"\s*[:#][:#\s]*{REFERENCE}",
    re.I,
)
NUMBER_RES = (
    re.compile(
        rf"\b(?:invoice|delivery note|packing slip|document)"
        rf"\s*(?:number|no\b\.?|id\b|#)[:#\s]*{REFERENCE}",
        re.I,
    ),
    re.compile(r"\binvoice\s+([A-Z]{2,}[/_-][A-Z0-9_/-]*\d)", re.I),
    re.compile(r"^#\s*([A-Z0-9_/-]*\d[A-Z0-9_/-]*)$", re.I),
)
# Lower rank wins when a document states several totals.
TOTALS = (
    (0, r"grand total|total ttc"),
    (1, r"total(?! ht\b| tax| vat| amount due| due)"),
    (2, r"total amount due|total due|amount due"),
    (3, r"balance due"),
)
CHARGE_RE = re.compile(r"^(tax|sales tax|vat|gst|cgst|sgst|igst|shipping|freight|discount)\b", re.I)
SUBTOTAL_RE = re.compile(r"^(sub ?-?total|total ht)\b", re.I)
# A charge ends in an amount with two decimals, which keeps tax registration numbers out.
MONEY_END_RE = re.compile(r"[.,]\d{2}\s*(?:[€£₹]|EUR|USD|INR)?$")
PERCENT_RE = re.compile(r"\d+(?:[.,]\d+)?\s*%")
SECTION_RE = re.compile(r"^-{2,}.*-{2,}$")
IGNORE_RE = re.compile(r"^(?:(?:Date|Supplier|Buyer)\s*:.*|SKU\s+Description\s+.*|[-=_ ]+)$", re.I)


def kind_of(rows: list[Row]) -> str:
    texts = [r.text.lower() for r in rows]
    if any(re.match(r"(delivery note|packing slip)(?!.*\b(ref|reference)\b)", t) for t in texts):
        return "delivery"
    if any(re.fullmatch(r"(.* )?purchase order( .{0,20})?", t) and ":" not in t for t in texts):
        return "po"
    if any(re.search(r"\bpro ?forma\b", t) for t in texts):
        raise ExtractError("A pro forma invoice is not a bill; it was not imported")
    return "invoice" if any(re.search(r"invoice|\bbill\b", t) for t in texts) else ""


def document_number(rows: list[Row]) -> str:
    for pattern in NUMBER_RES:
        for row in rows:
            if match := pattern.search(row.text):
                return match[1]
    return ""


def stated_total(rows: list[Row]) -> Decimal | None:
    found: list[tuple[int, int, Decimal]] = []
    for position, row in enumerate(rows):
        for rank, words in TOTALS:
            # A total normally starts its row. Side-by-side blocks can push it to the middle,
            # where it is accepted only when written with a colon.
            start = re.match(rf"(?:{words})\b", row.text, re.I)
            inside = re.search(rf"(?<!sub )(?<!sub)(?<![\w-])(?:{words})\s*:", row.text, re.I)
            if match := start or inside:
                if values := amounts(row.text[match.start() :]):
                    found.append((rank, position, values[-1]))
                break
    return min(found)[2] if found else None


def _ambiguous(match: re.Match[str]) -> bool:
    """With no price, a number just before the quantity means the columns cannot be told apart."""
    return match["price"] is None and bool(re.search(r"(?:^|\s)\d[\d,.]*$", match["desc"]))


def _plain_line(row: Row) -> Item | None:
    match = LINE_RE.match(row.text)
    if not match or _ambiguous(match) or match["desc"].endswith(":"):
        return None
    price = match["price"]
    return Item(
        match["sku"],
        match["desc"],
        to_decimal(match["qty"]),
        to_decimal(price) if price else None,
        Evidence(row.page, row.line, row.text),
    )


def _charge_amounts(text: str) -> list[Decimal]:
    return amounts(PERCENT_RE.sub(" ", text)) if MONEY_END_RE.search(text) else []


def _is_field(text: str) -> bool:
    return bool(
        PO_RE.search(text)
        or any(p.search(text) for p in NUMBER_RES)
        or IGNORE_RE.match(text)
        or text.upper() in ("PURCHASE ORDER", "DELIVERY NOTE", "INVOICE")
        or any(re.match(rf"(?:{words})\b", text, re.I) for _, words in TOTALS)
    )


def extract(name: str, data: bytes) -> Document:
    rows = read_rows(name, data)
    kind = kind_of(rows)
    if not kind:
        raise ExtractError(f"{name}: no purchase order, delivery note or invoice heading")
    number = document_number(rows)
    references = [m[1] for row in rows if (m := PO_RE.search(row.text))]
    po_number = references[0] if references else ""
    if kind == "po":
        number = number or po_number
        po_number = po_number or number
    if not number:
        raise ExtractError(f"{name}: missing document number")

    tabular = any(header(row) for row in rows)
    columns: tuple[Column, ...] = ()
    summary = False
    items: list[Item] = []
    unread: list[Evidence] = []
    charges: list[Charge] = []
    for row in rows:
        if not row.text:
            continue
        here = Evidence(row.page, row.line, row.text)
        if tabular and (found := header(row)):
            columns, summary = found, False
        elif (charge := CHARGE_RE.match(row.text)) and (money := _charge_amounts(row.text)):
            sign = -1 if charge[1].lower() == "discount" else 1
            charges.append(Charge(charge[1].lower(), sign * abs(money[-1]), here))
            summary = True
        elif SUBTOTAL_RE.match(row.text) or SECTION_RE.match(row.text):
            continue  # sections have their own subtotals; more items may follow
        elif _is_field(row.text):
            summary = summary or bool(columns and amounts(row.text) and not PO_RE.search(row.text))
        elif not tabular:
            if (line := _plain_line(row)) and (kind == "delivery" or line.unit_price is not None):
                items.append(line)
            else:
                unread.append(here)
        elif columns:
            sku, description, values = split(row, columns)
            if summary:
                if len(values) >= 2:
                    unread.append(here)
            elif values and (line := item(row, sku, description, values)):
                items.append(line)
            elif items and not values and not re.search(r"\d", row.text):
                joined = f"{items[-1].description} {row.text}"
                items[-1] = replace(items[-1], description=joined)
            else:
                unread.append(here)

    if not items:
        raise ExtractError(f"{name}: no line items found")
    if kind != "delivery" and any(line.unit_price is None for line in items):
        raise ExtractError(f"{name}: a line has no unit price")
    po_number = (po_number or f"NO-PO-{number}").replace("/", "-")
    return Document(
        kind, number, po_number, tuple(items), stated_total(rows), tuple(unread), tuple(charges)
    )
