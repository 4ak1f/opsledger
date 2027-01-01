"""Read amounts written as 1,234.56 or 1.234,56."""

import re
from decimal import Decimal

NUMBER = re.compile(
    r"(?<![\w.,])-?(?:\d{1,3}(?:\.\d{3}){1,3},\d{2}|\d{1,12},(?:\d{4}|\d{2})(?!\d)|\d{1,2}(?:,\d{2}){1,4},\d{3}(?:\.\d+)?"
    r"|\d{1,3}(?:,\d{3}){1,3}(?:\.\d+)?|\d{1,12}(?:\.\d+)?)"
    r"(?![\w,]|\.\d)"
)
SYMBOLS = re.compile(r"^(?:[$€£₹]|Rs\.?|INR|USD|EUR|GBP)+|[€£₹]$", re.I)


def to_decimal(text: str) -> Decimal:
    if re.search(r",(?:\d{2}|\d{4})$", text):
        return Decimal(text.replace(".", "").replace(",", "."))
    return Decimal(text.replace(",", ""))


def word_value(word: str) -> Decimal | None:
    """The value of a word that is a number and nothing else (currency marks allowed)."""
    bare = SYMBOLS.sub("", word.strip("()"))
    return to_decimal(bare) if NUMBER.fullmatch(bare) else None


def amounts(text: str) -> list[Decimal]:
    cleaned = re.sub(r"[$€£₹]", " ", text)
    return [to_decimal(found) for found in NUMBER.findall(cleaned)]
