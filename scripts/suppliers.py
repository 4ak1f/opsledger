"""Check supplier-name matching against California's real purchase orders (public use).

    python scripts/suppliers.py purchase-order-data-2012-2015-.csv

The data gives each supplier a code, so we can count how often two spellings of one code are
brought together, and how often two different codes would wrongly be merged.
"""

import csv
import sys
from collections import defaultdict

from opsledger.store import supplier_key


def main() -> None:
    names: dict[str, set[str]] = defaultdict(set)
    with open(sys.argv[1], encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            code, name = row["Supplier Code"].strip(), row["Supplier Name"].strip()
            if code and name:
                names[code].add(name)
    every = {name for spellings in names.values() for name in spellings}
    varied = [spellings for spellings in names.values() if len(spellings) > 1]
    joined = sum(len({supplier_key(n) for n in spellings}) == 1 for spellings in varied)
    codes: dict[str, set[str]] = defaultdict(set)
    for code, spellings in names.items():
        for name in spellings:
            codes[supplier_key(name)].add(code)
    shared = {key: found for key, found in codes.items() if len(found) > 1}
    print(f"suppliers (codes): {len(names)}; spellings: {len(every)}")
    print(f"codes written more than one way: {len(varied)}; all spellings brought together: {joined}")
    print(f"name keys: {len(codes)}; keys covering more than one code: {len(shared)}")
    for key, found in sorted(shared.items(), key=lambda kv: -len(kv[1]))[:5]:
        print(f"  {key!r}: {len(found)} codes")


if __name__ == "__main__":
    main()
