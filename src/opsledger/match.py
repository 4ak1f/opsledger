"""Deterministic three-way matching. No model decides money."""

from collections import defaultdict
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

from rapidfuzz import fuzz

from .checks import gstin_is_valid, pack_size, tax_problems
from .records import Document, Evidence, Item

CENT = Decimal("0.01")
ZERO = Decimal(0)
SIMILAR_ENOUGH = 60


@dataclass(frozen=True)
class Suggestion:
    """A purchase order line that may be the same goods under another name. A person decides."""

    billed_sku: str
    po_sku: str
    po_description: str
    score: int


@dataclass(frozen=True)
class Source:
    """Where on an uploaded file a finding comes from."""

    file_id: int
    page: int
    line: int


@dataclass(frozen=True)
class Issue:
    code: str
    sku: str
    message: str
    evidence: tuple[str, ...]
    amount: Decimal = ZERO
    suggestion: Suggestion | None = None
    sources: tuple[Source, ...] = ()

    @property
    def key(self) -> str:
        return f"{self.code}:{self.sku}"


@dataclass(frozen=True)
class Line:
    """One row of the ordered / received / billed comparison."""

    sku: str
    description: str
    ordered: Decimal
    received: Decimal
    billed: Decimal
    agreed_price: Decimal | None
    billed_price: Decimal | None


def apply_links(documents: list[Document], links: dict[str, str]) -> list[Document]:
    """Rename item codes that a person has confirmed are the same goods."""
    return [
        replace(d, items=tuple(replace(i, sku=links.get(i.sku, i.sku)) for i in d.items)) for d in documents
    ]


Grouped = dict[str, dict[str, list[tuple[Document, Item]]]]


def _group(documents: list[Document]) -> Grouped:
    lines: Grouped = defaultdict(lambda: defaultdict(list))
    for document in documents:
        for item in document.items:
            lines[document.kind][item.sku].append((document, item))
    return lines


def _quantity(found: list[tuple[Document, Item]]) -> Decimal:
    return sum((item.quantity for _, item in found), ZERO)


def compare(documents: list[Document]) -> list[Line]:
    lines = _group(one_copy(documents)[0])
    skus = dict.fromkeys(sku for kind in ("po", "delivery", "invoice") for sku in lines[kind])
    rows = []
    for sku in skus:
        everything = [pair for kind in ("po", "invoice", "delivery") for pair in lines[kind].get(sku, [])]
        ordered = lines["po"].get(sku, [])
        billed = lines["invoice"].get(sku, [])
        rows.append(
            Line(
                sku,
                everything[0][1].description,
                _quantity(ordered),
                _quantity(lines["delivery"].get(sku, [])),
                _quantity(billed),
                ordered[0][1].unit_price if ordered else None,
                billed[0][1].unit_price if billed else None,
            )
        )
    return rows


def _cite(document: Document, item: Item) -> str:
    where = item.evidence
    return f"{document.number} page {where.page} line {where.line}: {where.text}"


def _source(document: Document, evidence: Evidence) -> Source:
    return Source(document.file_id, evidence.page, evidence.line)


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def _line_total(item: Item) -> Decimal:
    if item.amount is not None:
        return item.amount
    return _money(item.quantity * (item.unit_price or ZERO))


def _document_issues(document: Document) -> list[Issue]:
    """Problems inside one document: unreadable text, sums that do not add up, extra charges."""
    issues = []
    for line in document.unread:
        where = f"{document.number} page {line.page} line {line.line}"
        message = f"Line not understood, check it by hand ({where})"
        key = f"{document.number}-p{line.page}l{line.line}"
        source = (_source(document, line),)
        issues.append(Issue("UNREAD_LINE", key, message, (f"{where}: {line.text}",), sources=source))
    if document.total is not None and all(i.unit_price is not None for i in document.items):
        added = sum(map(_line_total, document.items), sum((c.amount for c in document.charges), ZERO))
        if added != document.total:
            message = f"{document.number} states total {document.total}, what was read adds to {added}"
            gap = abs(document.total - added)
            issues.append(Issue("TOTAL_MISMATCH", document.number, message, (), gap))
    for item in document.items:
        if item.amount is None or item.unit_price is None:
            continue
        gap = abs(item.quantity * item.unit_price - item.amount)
        if gap > CENT:
            key = f"{document.number}-p{item.evidence.page}l{item.evidence.line}"
            message = f"{item.quantity} x {item.unit_price} is not {item.amount}; check the line"
            source = (_source(document, item.evidence),)
            evidence = (_cite(document, item),)
            issues.append(Issue("LINE_TOTAL", key, message, evidence, _money(gap), sources=source))
    for number in document.gstins:
        if not gstin_is_valid(number):
            message = f"GST number {number} on {document.number} fails its check digit"
            issues.append(Issue("BAD_TAX_NUMBER", number, message, ()))
    for label, message, money in tax_problems(document):
        issues.append(Issue("TAX_MISMATCH", f"{document.number}-{label}", message, (), money))
    if document.kind == "invoice":
        for charge in document.charges:
            if charge.label in ("shipping", "freight"):
                key = f"{document.number}-{charge.label}"
                message = f"{charge.label} of {charge.amount} is billed on top of the items"
                evidence = (f"{document.number} page {charge.evidence.page}: {charge.evidence.text}",)
                source = (_source(document, charge.evidence),)
                issues.append(Issue("EXTRA_CHARGE", key, message, evidence, charge.amount, sources=source))
    return issues


def _duplicates(invoices: list[Document]) -> list[Issue]:
    issues = []
    numbers = [d.number for d in invoices]
    for number in sorted({n for n in numbers if numbers.count(n) > 1}):
        issues.append(Issue("DUPLICATE_INVOICE", number, f"Invoice {number} was uploaded twice", ()))
    seen: dict[tuple[tuple[str, Decimal, Decimal | None], ...], str] = {}
    for invoice in invoices:
        content = tuple(sorted((i.sku, i.quantity, i.unit_price) for i in invoice.items))
        first = seen.setdefault(content, invoice.number)
        if first != invoice.number:
            message = f"{invoice.number} bills exactly the same lines as {first}"
            total = sum(map(_line_total, invoice.items), ZERO)
            issues.append(Issue("POSSIBLE_DUPLICATE", invoice.number, message, (), total))
    return issues


def _suggest(sku: str, item: Item, lines: Grouped) -> Suggestion | None:
    """Offer the most similar ordered line that has not been billed under its own code."""
    best: Suggestion | None = None
    for po_sku, found in lines["po"].items():
        if po_sku in lines["invoice"]:
            continue
        other = found[0][1].description
        score = round(fuzz.token_set_ratio(item.description.lower(), other.lower()))
        if score >= SIMILAR_ENOUGH and (best is None or score > best.score):
            best = Suggestion(sku, po_sku, other, score)
    return best


def one_copy(documents: list[Document]) -> tuple[list[Document], list[Issue]]:
    """A purchase order or delivery note uploaded twice under one number counts once.

    Where the two differ, the later upload is taken to be the revised one. Invoices are left
    as they are: a bill that arrives twice is the thing to catch.
    """
    latest: dict[tuple[str, str], int] = {}
    issues = []
    for position, document in enumerate(documents):
        if document.kind == "invoice":
            continue
        key = (document.kind, document.number)
        if key in latest:
            earlier = documents[latest[key]]
            label = "Purchase order" if document.kind == "po" else "Delivery note"
            same = _content(earlier) == _content(document)
            code = "DUPLICATE_COPY" if same else "CHANGED_COPY"
            message = (f"{label} {document.number} was uploaded twice; counted once" if same else
                       f"{label} {document.number} has two different versions; the later upload is used")
            issues.append(Issue(code, f"{document.kind}-{document.number}", message, ()))
        latest[key] = position
    kept = [d for n, d in enumerate(documents) if d.kind == "invoice" or latest[(d.kind, d.number)] == n]
    return kept, issues


def _content(document: Document) -> list[tuple[str, Decimal, Decimal]]:
    return sorted((i.sku, i.quantity, i.unit_price or ZERO) for i in document.items)


def match(documents: list[Document], price_tolerance: Decimal = CENT) -> list[Issue]:
    """Compare all documents that share one PO number."""
    documents, repeated = one_copy(documents)
    lines = _group(documents)
    issues = [issue for document in documents for issue in _document_issues(document)] + repeated
    present = {document.kind for document in documents}
    for kind, label in (("po", "purchase order"), ("delivery", "delivery note"), ("invoice", "invoice")):
        if kind not in present:
            issues.append(Issue("MISSING_DOCUMENT", kind, f"No {label} uploaded", ()))
    agreed_in = {d.currency for d in documents if d.kind == "po" and d.currency}
    for document in documents:
        if document.kind == "invoice" and document.currency and agreed_in - {document.currency}:
            ordered_in = ", ".join(sorted(agreed_in))
            message = f"{document.number} is in {document.currency}, the order is in {ordered_in}"
            issues.append(Issue("CURRENCY_MISMATCH", document.number, message, ()))
    issues += _duplicates([d for d in documents if d.kind == "invoice"])
    if "invoice" not in present or "po" not in present:
        return issues

    for sku, found in lines["invoice"].items():
        kinds = ("po", "delivery", "invoice")
        cited = tuple(_cite(d, i) for kind in kinds for d, i in lines[kind].get(sku, []))
        billed = _quantity(found)
        sources = tuple(_source(d, i.evidence) for kind in kinds for d, i in lines[kind].get(sku, []))
        first = len(issues)
        ordered_lines = lines["po"].get(sku, [])
        size = max((pack_size(i.description) for _, i in ordered_lines + found), default=0)
        wanted = _quantity(ordered_lines)
        if size > 1 and wanted and billed != wanted and billed in (wanted * size, wanted / size):
            message = f"Billed {billed}, ordered {wanted}: one side may count packs of {size}"
            issues.append(Issue("UNIT_CHECK", sku, message, cited))
        price = found[0][1].unit_price or ZERO
        if sku not in lines["po"]:
            message = f"{sku} is billed but was never ordered"
            total = sum((_line_total(i) for _, i in found), ZERO)
            suggestion = _suggest(sku, found[0][1], lines)
            issues.append(Issue("NOT_ORDERED", sku, message, cited, total, suggestion, sources))
            continue
        ordered = _quantity(lines["po"][sku])
        received = _quantity(lines["delivery"].get(sku, []))
        if billed > ordered:
            message = f"Billed {billed}, ordered {ordered}"
            issues.append(Issue("OVER_ORDER", sku, message, cited, _money((billed - ordered) * price)))
        if "delivery" in present and billed > received:
            message = f"Billed {billed}, received {received}"
            issues.append(Issue("SHORT_DELIVERY", sku, message, cited, _money((billed - received) * price)))
        agreed = {i.unit_price for _, i in lines["po"][sku] if i.unit_price is not None}
        wrong = [
            i for _, i in found
            if i.unit_price is not None
            and all(abs(i.unit_price - p) > price_tolerance for p in agreed)
        ]
        if wrong:
            expected = ", ".join(str(p) for p in sorted(agreed))
            message = f"Billed at {wrong[0].unit_price}, agreed {expected}"
            over = sum((((i.unit_price or ZERO) - max(agreed)) * i.quantity for i in wrong), ZERO)
            issues.append(Issue("PRICE_MISMATCH", sku, message, cited, _money(max(over, ZERO))))
        issues[first:] = [replace(issue, sources=sources) for issue in issues[first:]]
    return issues


def cross_order_duplicates(invoices: list[tuple[str, int, str, Document]]) -> dict[str, list[Issue]]:
    """The same supplier's invoice number filed under two orders.

    Each entry is (order key, file id, normalised supplier, invoice). The later file carries the money.
    """
    seen: dict[tuple[str, str], tuple[str, Document]] = {}
    issues: dict[str, list[Issue]] = defaultdict(list)
    for order, _, supplier, invoice in sorted(invoices, key=lambda entry: entry[1]):
        if not supplier:
            continue
        first_order, first = seen.setdefault((supplier, invoice.number), (order, invoice))
        if first_order == order:
            continue  # the same order is already covered
        total = sum(map(_line_total, invoice.items), ZERO)
        for here, there, money in ((order, first, total), (first_order, invoice, ZERO)):
            message = f"Invoice {invoice.number} from this supplier is also filed under {there.po_number}"
            key = f"{invoice.number}-{there.po_number}"
            issues[here].append(Issue("REPEATED_INVOICE", key, message, (), money))
    return issues


def price_history(
    invoices: list[tuple[str, int, str, Document]], rise: Decimal = Decimal("0.05")
) -> tuple[dict[str, list[Issue]], list[dict[str, str]]]:
    """Follow what each supplier charges for an item from one order to the next.

    Returns findings by order key, and every price seen, oldest upload first.
    """
    first: dict[tuple[str, str], tuple[str, Decimal]] = {}
    issues: dict[str, list[Issue]] = defaultdict(list)
    history = []
    for order, _, supplier, invoice in sorted(invoices, key=lambda entry: entry[1]):
        if not supplier:
            continue
        for item in invoice.items:
            if not item.unit_price:
                continue
            history.append({"supplier": supplier, "sku": item.sku, "price": str(item.unit_price),
                            "order": order, "invoice": invoice.number})
            start_order, start = first.setdefault((supplier, item.sku), (order, item.unit_price))
            if start_order != order and item.unit_price > start * (1 + rise):
                percent = ((item.unit_price / start - 1) * 100).quantize(Decimal(1))
                since = start_order.split("~")[0]
                message = f"Price up {percent}% since {since}: {start} to {item.unit_price}"
                source = (Source(invoice.file_id, item.evidence.page, item.evidence.line),)
                evidence = (_cite(invoice, item),)
                issues[order].append(Issue("PRICE_CREEP", item.sku, message, evidence, sources=source))
    return issues, history


def at_risk(issues: list[Issue]) -> Decimal:
    """Money that should be checked before paying. Overlapping reasons on one item count once."""
    per_item: dict[str, Decimal] = {}
    for issue in issues:
        if issue.code not in ("TOTAL_MISMATCH", "LINE_TOTAL"):
            per_item[issue.sku] = max(per_item.get(issue.sku, ZERO), issue.amount)
    return sum(per_item.values(), ZERO)
