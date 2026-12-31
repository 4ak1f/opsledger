"""Checks on tax, currency, tax numbers, pack sizes and prices over time. All are arithmetic."""

import re
from decimal import ROUND_HALF_UP, Decimal

from .records import Document

CURRENCIES = {
    "INR": r"₹|\bINR\b|\bRs\.?(?=\s?\d)",
    "USD": r"\$|\bUSD\b",
    "EUR": r"€|\bEUR\b",
    "GBP": r"£|\bGBP\b",
}
GSTIN_RE = re.compile(r"\bGSTIN?(?:\s*(?:No\.?|Number))?\s*[:#-]?\s*([0-9A-Z]{15})\b", re.I)
GSTIN_SHAPE = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}")
CODE = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
RATE_RE = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*%")
PACK_RE = re.compile(
    r"\b(?:box|pack|case|carton|bag|set|pkt|packet)\s+of\s+(\d{1,4})\b|\b(\d{1,4})\s*/\s*(?:box|pack|case)\b",
    re.I,
)
TAXES = ("tax", "sales tax", "vat", "gst", "cgst", "sgst", "igst", "mwst", "ust", "tva", "जीएसटी")


def currency(texts: list[str]) -> str:
    """The one currency a document uses, or nothing if it shows none or several."""
    found = [code for code, mark in CURRENCIES.items() if any(re.search(mark, t) for t in texts)]
    return found[0] if len(found) == 1 else ""


def gstin_is_valid(number: str) -> bool:
    """India's GST number ends in a check character computed from the other fourteen."""
    if not GSTIN_SHAPE.fullmatch(number):
        return False
    total = 0
    for position, character in enumerate(number[:14]):
        product = CODE.index(character) * (1 + position % 2)
        total += product // 36 + product % 36
    return CODE[(36 - total % 36) % 36] == number[14]


def gstins(texts: list[str]) -> tuple[str, ...]:
    return tuple(m[1].upper() for t in texts for m in GSTIN_RE.finditer(t))


def tax_problems(document: Document) -> list[tuple[str, str, Decimal]]:
    """(key, message, money) for tax lines that do not follow from their own rate."""
    taxes = [c for c in document.charges if c.label in TAXES]
    goods = sum(
        (i.amount if i.amount is not None else i.quantity * (i.unit_price or Decimal(0))
         for i in document.items), Decimal(0),
    )
    problems = []
    for charge in taxes:
        rate = RATE_RE.search(charge.evidence.text)
        if not rate or document.unread or not goods:
            continue  # without every line, the base of the tax is not known
        expected = (goods * Decimal(rate[1]) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        if abs(expected - charge.amount) > Decimal("0.05"):
            message = f"{charge.label.upper()} at {rate[1]}% of {goods} is {expected}, billed {charge.amount}"
            problems.append((charge.label, message, max(charge.amount - expected, Decimal(0))))
    split = {c.label: c.amount for c in taxes if c.label in ("cgst", "sgst")}
    if len(split) == 2 and split["cgst"] != split["sgst"]:
        message = f"CGST {split['cgst']} and SGST {split['sgst']} should be equal"
        problems.append(("split", message, abs(split["cgst"] - split["sgst"])))
    return problems


def pack_size(description: str) -> int:
    found = PACK_RE.search(description)
    return int(found[1] or found[2]) if found else 0
