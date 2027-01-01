"""Read business documents into typed records, keeping where each value came from."""

import os
import re
from dataclasses import replace
from decimal import Decimal

from .assist import Ask, choose, local_model
from .checks import currency, gstins
from .corrections import pattern as line_shape
from .lines import MONEY, adds_up, candidates, line_sum
from .money import amounts, to_decimal
from .reader import ExtractError, Row, read_rows
from .records import Charge, Document, Evidence, Item
from .table import Column, header, item, split

__all__ = ["Document", "Evidence", "ExtractError", "Item", "extract"]

LINE_RE = re.compile(
    r"^(?P<sku>[A-Z0-9][A-Z0-9-]{2,})\s+(?P<desc>.+?)\s+(?P<qty>\d{1,3}(?:,\d{3}){1,3}(?:\.\d+)?|\d{1,12}(?:\.\d+)?)"
    r"(?:\s+(?:(?:₹|\$|€|£|Rs\.?|INR|USD|EUR|GBP)\s?)?(?P<price>\d[\d,]{0,15}\.\d{2}|\d[\d.]{0,15},\d{2})"
    r"(?:\s?(?:₹|€|£|INR|USD|EUR|GBP))?)?$"
)
REFERENCE = r"([A-Z0-9_/-]*(?:\d\.(?=\d))*\d[A-Z0-9_/-]*(?:\.(?=\d)[0-9A-Z_/-]+)*)"
PO_RE = re.compile(
    rf"\b(?:bestellnummer|bestell-?nr\.?|bon de commande n°?|क्रय आदेश संख्या|po reference|po number|"
    rf"po no\.?|po #|customer po|purchase order(?: number| no\.?| #)?)"
    rf"(?:\s*[:#][:#\s]*|(?<=n°)\s*){REFERENCE}",
    re.I,
)
# Used when no purchase order is named: many trades call the order a contract or an order.
ORDER_RES = (
    re.compile(
        rf"(?<!alt )\b(?:contract|order(?:\s*/\s*rev)?)\s*(?:(?:number|no\b\.?|#)\s*:?|:)\s*{REFERENCE}", re.I
    ),
    re.compile(r"\bcontract(?:\s*/\s*revision)?\s+(\d{5,})\b", re.I),
)
INVOICE_LABEL = re.compile(r"\binvoice\s*#", re.I)
# A label that heads a column, with its value printed underneath.
ORDER_LABEL = re.compile(r"(?<!alt )\b(?:contract\s*/\s*revision|order\s*#|contract\s*#)", re.I)
NUMBER_RES = (
    re.compile(rf"(?:rechnung(?: des versicherers)?|\(\d{{3}}\))\s*(?:nr\.?|#)[:#\s]*{REFERENCE}", re.I),
    re.compile(rf"\bbeleg-?\s*(?:nr\.?|nummer)[:#\s]*{REFERENCE}", re.I),
    re.compile(r"^facture\s+([A-Z]{1,4}[-/]?\d[A-Z0-9_/-]*)", re.I),
    re.compile(
        rf"(?:rechnungs-?\s*(?:nummer|nr\.?)|facture\s*n[°o]\.?|"
        rf"numéro de facture|बीजक संख्या|इनवॉइस संख्या|बिल संख्या|चालान संख्या)[:#\s]*{REFERENCE}",
        re.I,
    ),
    re.compile(
        rf"\b(?:invoice|delivery note|packing slip|document)"
        rf"\s*(?:number|no\b\.?|id\b|#)[:#\s]*{REFERENCE}",
        re.I,
    ),
    re.compile(rf"\binv\s*(?:no\b\.?|#)[:#\s]*{REFERENCE}", re.I),
    re.compile(r"^invoice\s+(\d{4,}(?:-\d+)?)$", re.I),
    re.compile(r"\binvoice\s*#\D{0,12}?(\d{4,}(?:-\d+)?)\b", re.I),
    re.compile(r"\binvoice\s+([A-Z]{2,}[/_-][A-Z0-9_/-]*\d)", re.I),
    re.compile(r"^#\s*([A-Z0-9_/-]*\d[A-Z0-9_/-]*)$", re.I),
)
# Lower rank wins when a document states several totals.
TOTALS = (
    (0, r"grand total|total ttc|gross total|gross amount|gesamtbetrag(?! der\b)|rechnungsbetrag|कुल योग|"
        r"bruttosumme|rechnungssumme brutto|"
        r"कुल राशि"),
    (1, r"totals?(?! ht\b| tax| vat| amount due| due| spots)"),
    (2, r"total amount due|total due|amount due|due payable|zahlbetrag"),
    (3, r"balance due"),
)
# Only a labelled supplier is taken. A letterhead is not guessed at; a person can fill it in.
SUPPLIER_RE = re.compile(
    r"\b(?:supplier|vendor|seller)(?:\s+name)?\s*:\s*(.+?)(?=\s+[A-Za-z][A-Za-z ]{0,15}:|$)", re.I
)
CHARGE_RE = re.compile(
    r"^(tax|sales tax|vat|gst|cgst|sgst|igst|shipping|freight|discount|mwst|ust|tva|versand|livraison|"
    r"steuerbetrag|steuerbasisbetrag ust|जीएसटी)(?![^\W\d_])", re.I
)
SUBTOTAL_RE = re.compile(r"^(sub ?-?total|total ht|zwischensumme|nettobetrag|sous-total|उप ?योग)", re.I)
# A charge ends in an amount with two decimals, which keeps tax registration numbers out.
MONEY_END_RE = re.compile(r"[.,]\d{2}\s*(?:[€£₹]|EUR|USD|INR)?$")
PERCENT_RE = re.compile(r"\d+(?:[.,]\d+)?\s*%")
SECTION_RE = re.compile(r"^-{2,}.*-{2,}$")
IGNORE_RE = re.compile(
    r"^(?:(?:Date|Supplier|Vendor|Seller|Buyer)\s*:.*|SKU\s+Description\s+.*|[-=_ ]+)$", re.I
)


AGREED = r"contract|orders?|order confirmation|confirmation contract|insertion order"
AGREED_RE = re.compile(
    rf"^(?:{AGREED})$|^(?:order|station) confirmation\b|^insertion order\b|confirmation contract$|/ order$"
)


# A heading row that says the document is something other than a bill or an order.
REFERENCE_TAIL = r"(?:\s*(?:no\.?|number|#)\s*[:#]?\s*\S+)?"
NOT_A_BILL = (
    (re.compile(r"(?:rechnungskor ?rektur|avoir)\b.{0,60}"),
     "A credit note changes a bill and is not matched yet; adjust the order by hand"),
    (re.compile(rf"(?:tax )?(?:credit (?:note|memo)|debit (?:note|memo)){REFERENCE_TAIL}"),
     "A credit or debit note changes a bill and is not matched yet; adjust the order by hand"),
    (re.compile(rf"(?:sales |price )?quotation{REFERENCE_TAIL}|(?:sales |price )?(?:quote|estimate)"
                r"(?:\s*(?:no\.?|number|#)\s*[:#]?\s*\S+)?"),
     "A quotation or estimate is not a bill; it was not imported"),
    (re.compile(r"(?:statement of account|account statement|customer statement)"),
     "A statement of account lists earlier bills; it was not imported"),
)


def kind_of(rows: list[Row]) -> str:
    texts = [r.text.lower() for r in rows]
    own_number = any(re.search(r"\binv(?:oice)?\s*(?:#|number|no\b)\.?\s*:?\s*\S*\d", t) for t in texts[:25])
    for t in texts[:12]:
        for heading, why in NOT_A_BILL:
            # "Estimate" also labels columns on some real invoices, which state their own number.
            if heading.fullmatch(t.strip(" :")) and not (own_number and "estimate" in t):
                raise ExtractError(why)
    # "Lieferschein-Nr: ..." on an invoice only points at the delivery; it is not the heading.
    note = r"(lieferschein|bon de livraison|डिलीवरी चालान)(?!\s*-?\s*(?:nr\b|nummer|datum|vom))"
    if any(re.match(note, t) for t in texts):
        return "delivery"
    if any(re.match(r"(bestellung|bon de commande|क्रय आदेश)(?!.*(संख्या|n°))", t) and ":" not in t
           for t in texts):
        return "po"
    if any(re.match(r"(delivery note|packing slip)(?!.*\b(ref|reference)\b)", t) for t in texts):
        return "delivery"
    if any(re.fullmatch(r"(.* )?purchase order( .{0,20})?", t) and ":" not in t for t in texts):
        return "po"
    if any(re.search(r"\bpro ?forma\b", t) for t in texts):
        raise ExtractError("A pro forma invoice is not a bill; it was not imported")
    # A contract or order confirmation is what was agreed, like a purchase order, even when its
    # small print mentions invoices. A real invoice states its own number or date.
    numbered = any(re.search(r"\binv(?:oice)?\s*(?:#|number|no\b|date)", t) for t in texts[:25])
    if not numbered and any(AGREED_RE.search(t) for t in texts if len(t) < 60):
        return "po"
    billed = (r"invoice|\bbill\b|\brechnung|(?:handels|schluss|teil|abschlags)rechnung|\bfacture\b|"
              r"बीजक|इनवॉइस|कर चालान")
    return "invoice" if any(re.search(billed, t) for t in texts) else ""


# A delivery note's own number. On an invoice the same words only point at the delivery.
DELIVERY_NUMBER = re.compile(rf"lieferschein-?\s*(?:nummer|nr\.?)[:#\s]*{REFERENCE}", re.I)


def document_number(rows: list[Row], kind: str = "") -> str:
    for pattern in ((DELIVERY_NUMBER, *NUMBER_RES) if kind == "delivery" else NUMBER_RES):
        for row in rows:
            if match := pattern.search(row.text):
                # Letter spacing in some PDFs splits the first figure off: "Nr. 4 71102".
                rest = re.match(r" (\d{4,}[A-Z0-9/_-]*)", row.text[match.end(1) :])
                return match[1] + rest[1] if rest and len(match[1]) == 1 else match[1]
    return _under_label(rows, INVOICE_LABEL)


def _under_label(rows: list[Row], pattern: re.Pattern[str]) -> str:
    for position, row in enumerate(rows):
        label = pattern.search(row.text)
        if not label or not row.words:
            continue
        # Find where the label sits on the page from the character offsets of its words.
        offset, spans = 0, []
        for word in row.words:
            if offset < label.end() and offset + len(word.text) > label.start():
                spans.append((word.x0, word.x1))
            offset += len(word.text) + 1
        left, right = spans[0][0] - 25, spans[-1][1] + 25
        for below in rows[position + 1 : position + 3]:
            for word in below.words:
                middle = (word.x0 + word.x1) / 2
                value = word.text.strip(".,")
                if left <= middle <= right and re.fullmatch(r"\d{4,}(?:-\d+)?", value):
                    return value
    return ""


def order_number(rows: list[Row]) -> str:
    for pattern in ORDER_RES:
        for row in rows:
            if match := pattern.search(row.text):
                return match[1]
    return _under_label(rows, ORDER_LABEL)


def _total_value(text: str) -> Decimal | None:
    money = [to_decimal(m) for m in MONEY.findall(text)]
    if money and re.match(r"totals\b", text, re.I):
        return max(money)  # a row of column totals: gross, commission, net
    if money:
        return money[-1]
    values = amounts(text)
    return values[-1] if values else None


def _closer(
    items: list[Item], readings: list[list[Item]], total: Decimal | None, extra: Decimal
) -> list[Item]:
    """When nothing reconciles, prefer proven lines, or a reading nearer the total but not above it.

    The order is then flagged with a total mismatch, so a person knows lines are missing.
    """
    if total is None:
        return [] if items else readings[0]
    def gap(lines: list[Item]) -> Decimal:
        return abs(total - line_sum(lines, extra))

    best = min((r for r in readings if r and line_sum(r, extra) <= total), key=gap, default=[])
    if best and (not items or gap(best) < gap(items)):
        return best
    return [] if items else readings[0]


def supplier_name(rows: list[Row]) -> str:
    return next((m[1].strip() for row in rows if (m := SUPPLIER_RE.search(row.text))), "")


def letterhead(rows: list[Row]) -> str:
    """The first line that looks like a name, used to recognise a supplier someone named before."""
    skip = r"(?i).*(invoice|purchase order|delivery note|packing slip|contract|page \d|print date|:).*"
    for row in rows[:8]:
        if sum(c.isalpha() for c in row.text) >= 6 and not re.fullmatch(skip, row.text):
            return line_shape(row.text)
    return ""


def stated_total(rows: list[Row]) -> Decimal | None:
    found: list[tuple[int, int, Decimal]] = []
    for position, row in enumerate(rows):
        for rank, words in TOTALS:
            # A total normally starts its row. Side-by-side blocks can push it to the middle,
            # where it is accepted only when written with a colon.
            start = re.match(rf"(?:{words})\b", row.text, re.I)
            inside = re.search(
                rf"(?<!sub )(?<!sub)(?<!net )(?<!vat )(?<![\w-])(?:{words})\s*\$?:", row.text, re.I
            )
            # "Gross total" cannot mean anything else, so it counts wherever it stands.
            gross = re.search(r"\bgross total\b", row.text, re.I) if rank == 0 else None
            if match := start or inside or gross:
                if (value := _total_value(row.text[match.start() :])) is not None:
                    found.append((rank, position, value))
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
    return from_rows(name, read_rows(name, data), _model())


def _model() -> Ask | None:
    """Off unless OPSLEDGER_MODEL_URL points at a model running on this machine."""
    url = os.environ.get("OPSLEDGER_MODEL_URL", "")
    return local_model(url, os.environ.get("OPSLEDGER_MODEL", "qwen2.5:1.5b")) if url else None


def from_rows(name: str, rows: list[Row], ask: Ask | None = None) -> Document:
    """The same reading, starting from rows already taken from the file."""
    kind = kind_of(rows)
    if not kind:
        raise ExtractError(f"{name}: no purchase order, delivery note or invoice heading")
    number = document_number(rows, kind)
    references = [m[1] for row in rows if (m := PO_RE.search(row.text))]
    order = order_number(rows)
    po_number = references[0] if references else order
    number = number or (order if kind == "po" else "")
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
            elif values and (line := item(row, sku, description, values)) and (
                line.unit_price is not None
                or kind == "delivery"
                or not any(c.name in ("price", "amount") for c in columns)
            ):
                items.append(line)
            elif items and not values and not re.search(r"\d", row.text):
                joined = f"{items[-1].description} {row.text}"
                items[-1] = replace(items[-1], description=joined)
            else:
                unread.append(here)

    total = stated_total(rows)
    texts = [row.text for row in rows]
    extra = sum((c.amount for c in charges), Decimal(0))
    if not adds_up(items, total, extra):
        # The header-based reading does not reconcile. Take another reading only if it does.
        readings = candidates(rows)
        if items:
            # Never swap a working reading for "every row with money": an unexplained
            # extra such as a levy would then be counted as goods and the gap hidden.
            readings = readings[:-1]
        if better := next((r for r in readings if adds_up(r, total, extra)), None):
            items, unread = better, []
        elif closer := _closer(items, readings, total, extra):
            items, unread = closer, []
    if ask and total is not None and not adds_up(items, total, extra):
        try:
            if chosen := choose(rows, ask, total - extra):
                items, unread = chosen, []
        except (OSError, KeyError, ValueError):
            pass  # no model answering: the fixed rules' reading stands, with its warnings
    if adds_up(items, total, extra):
        unread = []  # nothing with money can be missing: these are sub-rows and remarks
    if not items:
        raise ExtractError(f"{name}: no line items found")
    if kind != "delivery" and any(line.unit_price is None for line in items):
        raise ExtractError(f"{name}: a line has no unit price")
    po_number = (po_number or f"NO-PO-{number}").replace("/", "-")
    return Document(
        kind, number, po_number, tuple(items), total, tuple(unread), tuple(charges),
        supplier_name(rows), currency=currency(texts), gstins=gstins(texts), letterhead=letterhead(rows),
    )
