"""Score OpsLedger on real TV advertising invoices (Google's VRDU Ad-buy Forms, CC BY-SA 4.0).

    git clone https://github.com/google-research-datasets/vrdu
    python scripts/adbuy.py vrdu/ad-buy-form dev            # tune on these
    python scripts/adbuy.py vrdu/ad-buy-form test           # report these, never tune on them

The split is the dataset's own mixed-template split (10 + 100 to develop, 300 to test).
Reading a page is cached next to the dataset, so later runs take seconds.
"""

import argparse
import gzip
import json
import os
import pickle
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from functools import partial
from multiprocessing import Pool
from pathlib import Path

from opsledger import extract as E
from opsledger.money import to_decimal
from opsledger.reader import ExtractError, read_rows

SPLIT = "DeepForm-mixed_template-train_10-test_300-valid_100-SD_0.json"


def money(text: str) -> Decimal | None:
    try:
        return to_decimal(re.sub(r"[^\d.,-]", "", text)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def truth(record: dict) -> dict:
    numbers: set[str] = set()
    totals: set[Decimal] = set()
    lines: list[Decimal] = []
    for annotation in record["annotations"]:
        name = annotation[0]
        if name == "contract_num":
            numbers |= {value[0].strip() for value in annotation[1]}
        elif name == "gross_amount":
            totals |= {m for value in annotation[1] if (m := money(value[0])) is not None}
        elif isinstance(name, list) and "sub_amount" in name:
            for entity in annotation[1]:
                for field, value in zip(name, entity, strict=False):
                    if field == "sub_amount" and (m := money(value[0])) is not None:
                        lines.append(m)
    return {"numbers": numbers, "totals": totals, "lines": lines}


def rows_for(path: Path, cache: Path):
    stored = cache / f"{path.stem}.pickle"
    if stored.exists():
        return pickle.loads(stored.read_bytes())  # our own cache, written below
    try:
        rows = read_rows(path.name, path.read_bytes())
    except ExtractError as error:
        rows = str(error)
    stored.write_bytes(pickle.dumps(rows))
    return rows


def score(record: dict, folder: Path, cache: Path) -> dict:
    path = folder / "main" / "pdfs" / record["filename"]
    want = truth(record)
    rows = rows_for(path, cache)
    result = {"file": record["filename"], "imported": False, "why": "", "number": None, "total": None,
              "found": 0, "labelled": len(want["lines"]), "extracted": 0}
    number, total, items = set(), None, ()
    if isinstance(rows, str):
        result["why"] = rows
    else:
        total = E.stated_total(rows)
        number = {E.document_number(rows), E.order_number(rows)} - {""}
        try:
            document = E.from_rows(path.name, rows)
            items, result["imported"] = document.items, True
        except ExtractError as error:
            result["why"] = str(error).split(": ", 1)[-1]
    if want["numbers"]:
        # The labelled number is the station's order (contract) number.
        result["number"] = "right" if number & want["numbers"] else "wrong" if number else "missed"
    if want["totals"]:
        result["total"] = "right" if total in want["totals"] else "missed" if total is None else "wrong"
    got = Counter(
        (i.amount if i.amount is not None else i.quantity * (i.unit_price or 0)).quantize(Decimal("0.01"))
        for i in items
    )
    result["found"] = sum((got & Counter(want["lines"])).values())
    result["extracted"] = sum(got.values())
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("part", choices=("dev", "test"))
    parser.add_argument("--json", type=Path, help="also write per-document results here")
    args = parser.parse_args()
    split = json.loads((args.folder / "few_shot-splits" / SPLIT).read_text())
    names = split["test"] if args.part == "test" else split["train"] + split["valid"]
    with gzip.open(args.folder / "main" / "dataset.jsonl.gz", "rt") as handle:
        records = {r["filename"]: r for r in map(json.loads, handle)}
    cache = args.folder / "cache"
    cache.mkdir(exist_ok=True)
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    with Pool() as pool:
        results = pool.map(partial(score, folder=args.folder, cache=cache), [records[n] for n in names])
    print(f"{args.part}: {len(results)} documents, {sum(r['imported'] for r in results)} imported")
    for field in ("number", "total"):
        counts = Counter(r[field] for r in results if r[field])
        print(f"{field}: {dict(counts)} of {sum(counts.values())}")
    found, labelled, extracted = (sum(r[k] for r in results) for k in ("found", "labelled", "extracted"))
    print(f"line amounts: found {found} of {labelled} labelled; {found} of {extracted} read were right")
    for why, count in Counter(r["why"] for r in results if r["why"]).most_common(8):
        print(f"  not imported, {count}: {why}")
    if args.json:
        args.json.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
