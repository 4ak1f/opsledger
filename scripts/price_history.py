"""How often does the price of the same thing from the same supplier rise? Real purchase orders.

    python scripts/price_history.py purchase-order-data-2012-2015-.csv
"""

import csv
import re
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation


def main() -> None:
    bought: dict[tuple[str, str], list[tuple[datetime, str, Decimal]]] = defaultdict(list)
    with open(sys.argv[1], encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                when = datetime.strptime(row["Creation Date"], "%m/%d/%Y")
                price = Decimal(re.sub(r"[$, ]", "", row["Unit Price"]))
            except (ValueError, InvalidOperation):
                continue
            item = " ".join(row["Item Name"].upper().split())
            if row["Supplier Code"] and item and price > 0:
                key = (row["Supplier Code"], item)
                bought[key].append((when, row["Purchase Order Number"], price))
    repeats = risen = fallen = 0
    for lines in bought.values():
        lines.sort()
        first, last = lines[0], lines[-1]
        if first[1] == last[1]:
            continue  # one order only
        repeats += 1
        risen += last[2] > first[2] * Decimal("1.05")
        fallen += last[2] < first[2] * Decimal("0.95")
    print(f"supplier and item pairs bought on two or more orders: {repeats}")
    print(f"latest price more than 5% above the first: {risen} ({100 * risen / repeats:.0f}%)")
    print(f"latest price more than 5% below the first: {fallen} ({100 * fallen / repeats:.0f}%)")


if __name__ == "__main__":
    main()
