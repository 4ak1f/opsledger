"""Item lines in documents whose tables have no header we know.

Nothing here is trusted on looks alone. A line counts when quantity x price gives the printed
line total, or when the lines picked out add up to the total the document states itself.
"""

import re
from decimal import Decimal

from .money import to_decimal
from .reader import Row
from .records import Evidence, Item

MONEY = re.compile(r"(?<![\w.,])\$?(-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})(?![\w.,%])")
COUNT = re.compile(r"(?<![\w.,:$/-])(\d{1,4})\s*$")
FLAGGED = re.compile(r"^[A-Z]\s+\d{1,3}\s")
NUMBERED = re.compile(r"^(?:[A-Z]\s+)?\d{1,3}(?:\.0)?\s")
DATED = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
NOT_AN_ITEM = re.compile(r"total|balance|commission|\btax\b|amount due|payment|^week", re.I)


def _item(row: Row, quantity: Decimal, price: Decimal, amount: Decimal, end: int) -> Item:
    text = NUMBERED.sub("", row.text[:end]).strip(" $-") or row.text
    key = " ".join(text.upper().split())
    return Item(key, text, quantity, price, Evidence(row.page, row.line, row.text), amount)


def _from_amount(row: Row) -> Item | None:
    """The last amount on the row is the line total; a count before it is the quantity."""
    found = list(MONEY.finditer(row.text))
    if not found or NOT_AN_ITEM.search(row.text):
        return None
    amount = to_decimal(found[-1][1])
    before = row.text[: found[-1].start()]
    if len(found) > 1:  # "... 2 $50.00 $100.00": quantity, price, total
        price = to_decimal(found[-2][1])
        count = COUNT.search(row.text[: found[-2].start()])
        if count and Decimal(count[1]) * price == amount:
            return _item(row, Decimal(count[1]), price, amount, count.start())
    if count := COUNT.search(before):
        quantity = Decimal(count[1])
        if quantity and (amount / quantity) == (amount / quantity).quantize(Decimal("0.01")):
            return _item(row, quantity, amount / quantity, amount, count.start())
    return _item(row, Decimal(1), amount, amount, found[-1].start())


def proven(rows: list[Row]) -> list[Item]:
    """Rows where quantity x price is exactly the printed line total."""
    items = []
    for row in rows:
        found = list(MONEY.finditer(row.text))
        if len(found) < 2 or NOT_AN_ITEM.search(row.text):
            continue
        price, amount = to_decimal(found[-2][1]), to_decimal(found[-1][1])
        count = COUNT.search(row.text[: found[-2].start()])
        if count and Decimal(count[1]) and Decimal(count[1]) * price == amount:
            items.append(_item(row, Decimal(count[1]), price, amount, count.start()))
    return items


def candidates(rows: list[Row]) -> list[list[Item]]:
    """Different readings of the same page, most trustworthy first."""
    priced = [(row, line) for row in rows if (line := _from_amount(row))]
    return [
        proven(rows),
        [line for row, line in priced if FLAGGED.match(row.text)],
        [line for row, line in priced if NUMBERED.match(row.text)],
        [line for row, line in priced if DATED.search(row.text)],
        [line for _, line in priced],
    ]


def line_sum(items: list[Item], extra: Decimal = Decimal(0)) -> Decimal:
    """What the lines come to, working out any line that prints no total of its own."""
    zero = Decimal(0)
    return sum((i.quantity * (i.unit_price or zero) if i.amount is None else i.amount for i in items), extra)


def adds_up(items: list[Item], total: Decimal | None, extra: Decimal = Decimal(0)) -> bool:
    return bool(items) and total is not None and abs(line_sum(items, extra) - total) < Decimal("0.01")
