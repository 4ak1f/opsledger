"""Read item tables by column position, using the header row to name the columns."""

from dataclasses import dataclass, replace
from decimal import Decimal

from .money import word_value
from .reader import Row, Word
from .records import Evidence, Item

NAMES = {
    "description": "description", "item description": "description", "product title": "description",
    "details": "description", "service": "description", "particulars": "description",
    "product": "description", "item": "item", "sku": "sku", "code": "sku", "item code": "sku",
    "part": "sku", "part no": "sku", "qty": "quantity", "quantity": "quantity", "hours": "quantity",
    "units": "quantity", "rate": "price", "price": "price", "unit price": "price", "unit cost": "price",
    "amount": "amount", "total": "amount", "line total": "amount", "disc.%": "discount",
    "discount": "discount", "tax": "other", "taxes": "other", "tax(%)": "other", "vat": "other",
}
NUMERIC = ("quantity", "price", "amount", "discount", "other")
MONEY_COLUMNS = ("price", "amount")


def _is_money(text: str) -> bool:
    return any(c in "$€£₹" for c in text) or text[-3:-2] in (".", ",")


@dataclass(frozen=True)
class Column:
    name: str
    x0: float
    x1: float


def header(row: Row) -> tuple[Column, ...]:
    """Columns named by this row, or nothing if it is not a table header."""
    columns: list[Column] = []
    words = list(row.words)
    index = 0
    while index < len(words):
        for size in (2, 1):
            part = words[index : index + size]
            name = NAMES.get(" ".join(w.text.lower().strip(":") for w in part))
            if name and len(part) == size:
                columns.append(Column(name, part[0].x0, part[-1].x1))
                index += size
                break
        else:
            index += 1
    names = {c.name for c in columns}
    if "item" in names:
        role = "sku" if "description" in names else "description"
        columns = [replace(c, name=role) if c.name == "item" else c for c in columns]
        names = {c.name for c in columns}
    if "description" in names and names & {"quantity", "price", "amount"}:
        return tuple(columns)
    return ()


def _distance(word: Word, column: Column) -> float:
    middle = (word.x0 + word.x1) / 2
    return min(abs(word.x1 - column.x1), abs(word.x0 - column.x0), abs(middle - (column.x0 + column.x1) / 2))


def split(row: Row, columns: tuple[Column, ...]) -> tuple[str, str, dict[str, Decimal]]:
    """Return (sku, description, numbers by column) for one row under a header."""
    numeric = [c for c in columns if c.name in NUMERIC]
    zone = min(c.x0 for c in numeric) - 40
    text_start = next(c.x0 for c in columns if c.name == "description")
    sku_column = next((c for c in columns if c.name == "sku"), None)
    sku: list[str] = []
    words: list[str] = []
    values: dict[str, Decimal] = {}
    for word in row.words:
        value = word_value(word.text) if word.x0 >= zone else None
        if value is not None:
            column = min(numeric, key=lambda c: _distance(word, c))
            # A money figure replaces a bare count that drifted under the same column.
            if column.name not in values or (column.name in MONEY_COLUMNS and _is_money(word.text)):
                values[column.name] = value
        elif sku_column and sku_column.x0 < text_start and word.x1 <= text_start - 2:
            sku.append(word.text)
        elif word.x0 < zone or len(word.text) > 6:
            words.append(word.text)
    return " ".join(sku), " ".join(words), values


def item(row: Row, sku: str, description: str, values: dict[str, Decimal]) -> Item | None:
    """Build an item only when quantity and money can be established without guessing."""
    quantity, price, amount = (values.get(k) for k in ("quantity", "price", "amount"))
    if quantity is None and amount is not None and price in (None, amount):
        quantity, price = Decimal(1), amount
    discount = values.get("discount")
    if quantity is None or not description:
        return None
    if price is None and amount is not None:
        if not quantity:
            return None
        price = amount / quantity
        if price != price.quantize(Decimal("0.0001")):
            return None
    if discount and price is not None:
        price = (price * (100 - discount) / 100).quantize(Decimal("0.0001"))
    key = sku or " ".join(description.upper().split())
    evidence = Evidence(row.page, row.line, row.text)
    return Item(key, description, quantity, price, evidence, amount)
