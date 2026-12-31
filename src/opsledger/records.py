"""The typed records that reading produces and matching consumes."""

from dataclasses import dataclass
from decimal import Decimal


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
    amount: Decimal | None = None


@dataclass(frozen=True)
class Charge:
    label: str
    amount: Decimal
    evidence: Evidence


@dataclass(frozen=True)
class Document:
    kind: str
    number: str
    po_number: str
    items: tuple[Item, ...]
    total: Decimal | None = None
    unread: tuple[Evidence, ...] = ()
    charges: tuple[Charge, ...] = ()
    supplier: str = ""
    file_id: int = 0
    currency: str = ""
    gstins: tuple[str, ...] = ()
    letterhead: str = ""
