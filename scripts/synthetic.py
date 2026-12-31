"""Generate PDF document sets with known planted errors and score what OpsLedger reports."""

import io
import random
from collections import Counter
from decimal import Decimal

from reportlab.pdfgen import canvas

from opsledger.extract import extract
from opsledger.match import match
from opsledger.reader import ExtractError

WORDS = ["Steel", "Brass", "Nylon", "Zinc", "Copper", "Rubber"]
THINGS = ["bracket", "washer", "hinge", "valve", "clamp", "bearing", "spacer", "gasket"]
HEADERS = [
    ("Code", "Description", "Qty", "Unit Price", "Amount"),
    ("SKU", "Item", "Quantity", "Rate", "Line Total"),
    ("Part No", "Description", "Qty", "Price", "Total"),
]
FAULTS = ["none", "SHORT_DELIVERY", "PRICE_MISMATCH", "NOT_ORDERED", "OVER_ORDER"]


def render(kind: str, number: str, po: str, headers: tuple[str, ...], lines: list[tuple]) -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(50, 800, kind)
    label = "PO Number" if kind == "PURCHASE ORDER" else f"{kind.title()} No"
    page.drawString(50, 780, f"{label}: {number}")
    if kind != "PURCHASE ORDER":
        page.drawString(50, 765, f"PO Reference: {po}")
    priced = kind != "DELIVERY NOTE"
    xs = (50, 140, 350, 420, 500)[: 5 if priced else 3]
    for x, cell in zip(xs, headers, strict=False):
        page.drawString(x, 730, cell)
    y = 710
    total = Decimal(0)
    for sku, name, quantity, price in lines:
        cells = [sku, name, str(quantity), f"{price:,.2f}", f"{quantity * price:,.2f}"]
        for x, cell in zip(xs, cells, strict=False):
            page.drawString(x, y, cell)
        total += quantity * price
        y -= 18
    if priced:
        page.drawString(420, y - 10, f"Total {total:,.2f}")
    page.save()
    return buffer.getvalue()


def case(seed: int) -> tuple[str, set[str], list[bytes]]:
    rng = random.Random(seed)
    names = rng.sample([f"{w} {t}" for w in WORDS for t in THINGS], 5)
    order = [
        (f"P{seed}-{i}", name, rng.randint(2, 900), Decimal(rng.randint(5, 250000)) / 100)
        for i, name in enumerate(names[:4])
    ]
    received, billed = list(order), list(order)
    fault = FAULTS[seed % len(FAULTS)]
    target = rng.randrange(4)
    sku, name, quantity, price = order[target]
    if fault == "SHORT_DELIVERY":
        received[target] = (sku, name, quantity - 1, price)
    elif fault == "PRICE_MISMATCH":
        billed[target] = (sku, name, quantity, price + Decimal("0.50"))
    elif fault == "NOT_ORDERED":
        sku = f"P{seed}-X"
        billed.append((sku, names[4], 3, Decimal("9.99")))
    elif fault == "OVER_ORDER":
        billed[target] = received[target] = (sku, name, quantity + 5, price)
    headers = HEADERS[seed % len(HEADERS)]
    po = f"PO-{seed}"
    files = [
        render("PURCHASE ORDER", po, po, headers, order),
        render("DELIVERY NOTE", f"DN-{seed}", po, headers, received),
        render("INVOICE", f"INV-{seed}", po, headers, billed),
    ]
    expected = set() if fault == "none" else {f"{fault}:{sku}"}
    return fault, expected, files


def main(count: int = 500) -> None:
    exact = Counter()
    seen = Counter()
    false_alarms = missed = rejected = 0
    for seed in range(count):
        fault, expected, files = case(seed)
        seen[fault] += 1
        try:
            found = {i.key for i in match([extract("d.pdf", data) for data in files])}
        except ExtractError as error:
            rejected += 1
            if rejected <= 3:
                print(f"seed {seed}: {error}")
            continue
        false_alarms += len(found - expected)
        missed += len(expected - found)
        exact[fault] += found == expected
        if found != expected and sum(seen.values()) - sum(exact.values()) <= 3:
            print(f"seed {seed} {fault}: expected {expected}, found {found}")
    for fault in FAULTS:
        print(f"{fault:16} exactly right {exact[fault]}/{seen[fault]}")
    print(f"false alarms {false_alarms}, missed {missed}, sets rejected {rejected}, sets {count}")


if __name__ == "__main__":
    main()
