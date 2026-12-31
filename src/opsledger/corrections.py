"""What a person says a line really is. The file is never changed; corrections are laid over it."""

import re
from dataclasses import replace
from decimal import Decimal, InvalidOperation

from .records import Document, Evidence, Item


def number(value: str | None) -> Decimal | None:
    if value is None or not value.strip():
        return None
    try:
        parsed = Decimal(value.replace(",", "").strip())
    except InvalidOperation as error:
        raise ValueError(f"{value!r} is not a number") from error
    if not parsed.is_finite() or abs(parsed) >= Decimal("1e12"):
        raise ValueError(f"{value!r} is not a usable number")
    return parsed


def pattern(text: str) -> str:
    """A line with its figures blanked, to recognise the same kind of line on the next document."""
    return re.sub(r"\d+(?:[.,]\d+)*", "#", " ".join(text.casefold().split()))


def standing(fixes: list[dict[str, str]]) -> dict[tuple[int, int], dict[str, str]]:
    """The correction in force for each line: the latest one, unless it was undone."""
    latest: dict[tuple[int, int], dict[str, str]] = {}
    for fix in fixes:
        where = (int(fix["page"]), int(fix["line"]))
        if fix["action"] == "undo":
            latest.pop(where, None)
        else:
            latest[where] = fix
    return latest


def apply(document: Document, fixes: list[dict[str, str]]) -> Document:
    items = {(i.evidence.page, i.evidence.line): i for i in document.items}
    total = document.total
    changed = standing(fixes)
    for where, fix in changed.items():
        if fix["action"] == "total":
            total = number(fix["quantity"])
            continue
        items.pop(where, None)
        if fix["action"] == "ignore":
            continue
        quantity = number(fix["quantity"])
        assert quantity is not None
        price = number(fix["unit_price"])
        amount = None if price is None else (quantity * price).quantize(Decimal("0.01"))
        key = fix["sku"].strip() or " ".join(fix["description"].upper().split())
        evidence = Evidence(where[0], where[1], fix["text"])
        items[where] = Item(key, fix["description"].strip(), quantity, price, evidence, amount)
    touched = {where for where, fix in changed.items() if fix["action"] != "total"}
    return replace(
        document, total=total, items=tuple(v for _, v in sorted(items.items())),
        unread=tuple(u for u in document.unread if (u.page, u.line) not in touched),
        charges=tuple(c for c in document.charges if (c.evidence.page, c.evidence.line) not in touched),
    )
