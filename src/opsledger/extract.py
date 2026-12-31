"""Read business documents into typed records, keeping where each value came from."""

import io
import re
from dataclasses import dataclass
from decimal import Decimal

from pypdf import PdfReader

KINDS = {"PURCHASE ORDER": "po", "DELIVERY NOTE": "delivery", "INVOICE": "invoice"}
LINE_RE = re.compile(
    r"^(?P<sku>[A-Z0-9][A-Z0-9-]{2,})\s+(?P<desc>.+?)\s+(?P<qty>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s+(?P<price>\d[\d,]*\.\d{2}))?$"
)
NUMBER_RE = re.compile(r"^(?:Document|Invoice|PO|Delivery Note) (?:No|Number)\s*:\s*(\S+)$", re.I)
PO_REF_RE = re.compile(r"^PO Reference\s*:\s*(\S+)$", re.I)


TOTAL_RE = re.compile(r"^(?:Grand )?Total\s*:?\s*(\d[\d,]*\.\d{2})$", re.I)
# Lines that are known to carry no item. Anything else that is not understood is reported.
IGNORE_RE = re.compile(r"^(?:(?:Date|Supplier|Buyer)\s*:.*|SKU\s+Description\s+.*|[-=_ ]+)$", re.I)


class ExtractError(ValueError):
    """The document could not be understood; nothing is guessed."""


@dataclass(frozen=True)
class Evidence:
    page: int
    line: int
    text: str


@dataclass(frozen=True)
class Item:
    sku: str
    description: str
    quantity: Decimal
    unit_price: Decimal | None
    evidence: Evidence


@dataclass(frozen=True)
class Document:
    kind: str
    number: str
    po_number: str
    items: tuple[Item, ...]
    total: Decimal | None = None
    unread: tuple[Evidence, ...] = ()


def pages_of(name: str, data: bytes) -> list[str]:
    if name.lower().endswith(".pdf"):
        try:
            return [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]
        except Exception as error:
            raise ExtractError(f"{name}: not a readable PDF") from error
    try:
        return data.decode("utf-8").split("\f")
    except UnicodeDecodeError as error:
        raise ExtractError(f"{name}: only text-based PDF and UTF-8 text are supported") from error


def _ambiguous(match: re.Match[str]) -> bool:
    """With no price, a number just before the quantity means the columns cannot be told apart."""
    return match["price"] is None and bool(re.search(r"(?:^|\s)\d[\d,.]*$", match["desc"]))


def extract(name: str, data: bytes) -> Document:
    kind = number = po_number = ""
    items: list[Item] = []
    unread: list[Evidence] = []
    total: Decimal | None = None
    for page_number, page in enumerate(pages_of(name, data), start=1):
        for line_number, raw in enumerate(page.splitlines(), start=1):
            text = " ".join(raw.split())
            if not kind and text.upper() in KINDS:
                kind = KINDS[text.upper()]
            elif match := PO_REF_RE.match(text):
                po_number = match[1]
            elif match := NUMBER_RE.match(text):
                number = match[1]
            elif match := TOTAL_RE.match(text):
                total = Decimal(match[1].replace(",", ""))
            elif not text or IGNORE_RE.match(text):
                continue
            elif (match := LINE_RE.match(text)) and not _ambiguous(match):
                price = match["price"]
                items.append(
                    Item(
                        match["sku"],
                        match["desc"],
                        Decimal(match["qty"].replace(",", "")),
                        Decimal(price.replace(",", "")) if price else None,
                        Evidence(page_number, line_number, text),
                    )
                )
            else:
                unread.append(Evidence(page_number, line_number, text))
    if not kind:
        raise ExtractError(f"{name}: no PURCHASE ORDER, DELIVERY NOTE or INVOICE heading")
    if kind == "po":
        po_number = po_number or number
    if not number or not po_number:
        raise ExtractError(f"{name}: missing document number or PO reference")
    if not items:
        raise ExtractError(f"{name}: no line items found")
    if kind != "delivery" and any(item.unit_price is None for item in items):
        raise ExtractError(f"{name}: a line has no unit price")
    return Document(kind, number, po_number, tuple(items), total, tuple(unread))
