"""Score OCR reading of invoice totals and numbers on FATURA2 images (CC BY 4.0).

usage: python scripts/fatura.py test.parquet START COUNT [--show N]
Needs: pip install pyarrow, and Tesseract.
"""

import re
import sys
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal

import pyarrow.parquet as pq

from opsledger.extract import document_number, stated_total
from opsledger.reader import read_rows

TOTAL_TAG, NUMBER_TAG = 1, 12


def score(record: dict) -> tuple:
    def tagged(tag: int) -> list[str]:
        return [t for t, g in zip(record["tokens"], record["ner_tags"], strict=True) if g == tag]

    money = [t for t in tagged(TOTAL_TAG) if re.fullmatch(r"\$?\d[\d,]*\.\d{2}\$?", t)]
    numbers = [t for t in tagged(NUMBER_TAG) if re.search(r"\d", t)]
    want_total = Decimal(money[-1].strip("$").replace(",", "")) if money else None
    want_number = numbers[-1].lstrip("#") if numbers else None
    rows = read_rows("page.jpg", record["image"]["bytes"])
    total, number = stated_total(rows), document_number(rows)
    return (
        record["id"], want_total, total, want_number, number, " / ".join(r.text for r in rows)[:600],
    )


def main() -> None:
    path, start, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
    table = pq.read_table(path)
    # A fixed stride spreads the sample over the 50 templates.
    picked = [(start + i * 7) % table.num_rows for i in range(count)]
    records = table.take(picked).to_pylist()
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(score, records))
    for name, index in (("total", 1), ("number", 3)):
        known = [r for r in results if r[index] is not None]
        right = [r for r in known if r[index] == r[index + 1]]
        none = [r for r in known if not r[index + 1]]
        wrong = len(known) - len(right) - len(none)
        print(f"{name}: right {len(right)}, not found {len(none)}, wrong {wrong}, of {len(known)}")
        for r in [r for r in known if r[index] != r[index + 1]][:show]:
            print(f"  {r[0]} want {r[index]} got {r[index + 1]!r}\n    {r[5]}")


if __name__ == "__main__":
    main()
