"""Deterministic three-way matching. No model decides money."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .extract import Document, Item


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


def match(documents: list[Document], price_tolerance: Decimal = Decimal("0.01")) -> list[Issue]:
    """Compare all documents that share one PO number."""
    totals: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    lines: dict[str, dict[str, list[tuple[Document, Item]]]] = defaultdict(lambda: defaultdict(list))
    for document in documents:
        for item in document.items:
            totals[document.kind][item.sku] += item.quantity
            lines[document.kind][item.sku].append((document, item))

    issues: list[Issue] = []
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
