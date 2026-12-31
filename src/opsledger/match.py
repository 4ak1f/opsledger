"""Deterministic three-way matching. No model decides money."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .records import Document, Item


@dataclass(frozen=True)
class Issue:
    code: str
    sku: str
    message: str
    evidence: tuple[str, ...]

    @property
    def key(self) -> str:
        return f"{self.code}:{self.sku}"


def _cite(document: Document, item: Item) -> str:
    where = item.evidence
    return f"{document.number} page {where.page} line {where.line}: {where.text}"


def _document_issues(document: Document) -> list[Issue]:
    """Problems inside one document: text we could not read, and a total that does not add up."""
    issues = []
    for line in document.unread:
        where = f"{document.number} page {line.page} line {line.line}"
        message = f"Line not understood, check it by hand ({where})"
        key = f"{document.number}-p{line.page}l{line.line}"
        issues.append(Issue("UNREAD_LINE", key, message, (f"{where}: {line.text}",)))
    if document.total is not None and all(i.unit_price is not None for i in document.items):
        cent = Decimal("0.01")
        added = sum(
            (
                i.amount if i.amount is not None
                else (i.quantity * (i.unit_price or 0)).quantize(cent, ROUND_HALF_UP)
                for i in document.items
            ),
            sum((c.amount for c in document.charges), Decimal(0)),
        )
        if added != document.total:
            message = f"{document.number} states total {document.total}, what was read adds to {added}"
            issues.append(Issue("TOTAL_MISMATCH", document.number, message, ()))
    for row in document.items:
        if row.amount is None or row.unit_price is None:
            continue
        if abs(row.quantity * row.unit_price - row.amount) > Decimal("0.01"):
            where = _cite(document, row)
            key = f"{document.number}-p{row.evidence.page}l{row.evidence.line}"
            message = f"{row.quantity} x {row.unit_price} is not {row.amount}; check the line"
            issues.append(Issue("LINE_TOTAL", key, message, (where,)))
    if document.kind == "invoice":
        for charge in document.charges:
            if charge.label in ("shipping", "freight"):
                key = f"{document.number}-{charge.label}"
                message = f"{charge.label} of {charge.amount} is billed on top of the items"
                evidence = (f"{document.number} page {charge.evidence.page}: {charge.evidence.text}",)
                issues.append(Issue("EXTRA_CHARGE", key, message, evidence))
    return issues


def match(documents: list[Document], price_tolerance: Decimal = Decimal("0.01")) -> list[Issue]:
    """Compare all documents that share one PO number."""
    totals: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    lines: dict[str, dict[str, list[tuple[Document, Item]]]] = defaultdict(lambda: defaultdict(list))
    for document in documents:
        for item in document.items:
            totals[document.kind][item.sku] += item.quantity
            lines[document.kind][item.sku].append((document, item))

    issues = [issue for document in documents for issue in _document_issues(document)]
    present = {document.kind for document in documents}
    for kind, label in (("po", "purchase order"), ("delivery", "delivery note"), ("invoice", "invoice")):
        if kind not in present:
            issues.append(Issue("MISSING_DOCUMENT", kind, f"No {label} uploaded", ()))
    if "invoice" not in present or "po" not in present:
        return issues

    for sku, billed in totals["invoice"].items():
        kinds = ("po", "delivery", "invoice")
        cited = tuple(_cite(d, i) for kind in kinds for d, i in lines[kind].get(sku, []))
        if sku not in totals["po"]:
            issues.append(Issue("NOT_ORDERED", sku, f"{sku} is billed but was never ordered", cited))
            continue
        ordered = totals["po"][sku]
        received = totals["delivery"].get(sku, Decimal(0))
        if billed > ordered:
            issues.append(Issue("OVER_ORDER", sku, f"Billed {billed}, ordered {ordered}", cited))
        if "delivery" in present and billed > received:
            issues.append(Issue("SHORT_DELIVERY", sku, f"Billed {billed}, received {received}", cited))
        agreed = {i.unit_price for _, i in lines["po"][sku] if i.unit_price is not None}
        for _, item in lines["invoice"][sku]:
            assert item.unit_price is not None
            if all(abs(item.unit_price - price) > price_tolerance for price in agreed):
                expected = ", ".join(str(price) for price in sorted(agreed))
                message = f"Billed at {item.unit_price}, agreed {expected}"
                issues.append(Issue("PRICE_MISMATCH", sku, message, cited))
                break

    numbers = [d.number for d in documents if d.kind == "invoice"]
    for number in sorted({n for n in numbers if numbers.count(n) > 1}):
        issues.append(Issue("DUPLICATE_INVOICE", number, f"Invoice {number} was uploaded twice", ()))
    return issues
