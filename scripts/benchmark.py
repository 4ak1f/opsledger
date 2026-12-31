"""Compare what OpsLedger reads with the expected values shipped beside each PDF."""

import json
import sys
from pathlib import Path

from opsledger.extract import document_number, extract, stated_total
from opsledger.reader import ExtractError, read_rows


def main(folder: Path) -> None:
    files = numbers = totals = with_total = imported = 0
    for expected in sorted(folder.glob("*.json")):
        pdf = expected.with_suffix(".pdf")
        if not pdf.exists():
            continue
        truth = json.loads(expected.read_text(encoding="utf-8"))[0]
        files += 1
        rows = read_rows(pdf.name, pdf.read_bytes())
        number_ok = document_number(rows) == str(truth.get("invoice_number", "")).lstrip("#")
        total = stated_total(rows)
        total_ok = "amount" in truth and total is not None and abs(float(total) - truth["amount"]) < 0.005
        numbers += number_ok
        with_total += "amount" in truth
        totals += total_ok
        try:
            document = extract(pdf.name, pdf.read_bytes())
            imported += 1
            note = f"{len(document.items)} items, {len(document.unread)} unread lines"
        except ExtractError as error:
            note = str(error).split(": ", 1)[-1]
        print(f"{expected.stem:24} number {number_ok!s:5} total {total_ok!s:5} {note}")
    print(f"number {numbers}/{files}, total {totals}/{with_total}, imported {imported}/{files}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
