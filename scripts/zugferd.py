"""Score the reader on e-invoice PDFs that carry their own answers.

    python scripts/zugferd.py path/to/ZUGFeRD-corpus [--out results.json]

A ZUGFeRD or Factur-X invoice is a PDF with the same invoice attached as XML. The reader is given only
the printed pages; the number and total in the XML are the expected answers. Files from
https://github.com/ZUGFeRD/corpus.
"""

import argparse
import io
import json
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

import pypdf

from opsledger.extract import ExtractError, extract


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def expected(data: bytes) -> tuple[str, Decimal] | None:
    """(invoice number, grand total) from the attached XML."""
    for name, versions in pypdf.PdfReader(io.BytesIO(data)).attachments.items():
        if not name.lower().endswith(".xml"):
            continue
        root = ET.fromstring(versions[0])
        headers = ("ExchangedDocument", "HeaderExchangedDocument")
        number = next(
            (child.text for parent in root if _name(parent) in headers
             for child in parent if _name(child) == "ID" and child.text), None)
        total = next((e.text for e in root.iter() if _name(e) == "GrandTotalAmount" and e.text), None)
        if number and total:
            return number.strip(), Decimal(total.strip())
    return None


def score(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    try:
        answers = expected(data)
    except Exception as error:  # a damaged sample has no answers to score against
        return {"file": path.name, "outcome": "no answers", "detail": type(error).__name__}
    if not answers:
        return {"file": path.name, "outcome": "no answers", "detail": "no XML attached"}
    try:
        document = extract(path.name, data)
    except ExtractError as error:
        return {"file": path.name, "outcome": "refused", "detail": str(error).removeprefix(f"{path.name}: ")}
    return {
        "file": path.name, "outcome": "imported",
        "number": document.number == answers[0], "got_number": document.number, "want_number": answers[0],
        "total": "none" if document.total is None else document.total == answers[1],
        "got_total": str(document.total), "want_total": str(answers[1]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    found = [score(p) for p in sorted(args.folder.rglob("*")) if p.suffix.lower() == ".pdf"]
    scored = [r for r in found if r["outcome"] != "no answers"]
    imported = [r for r in scored if r["outcome"] == "imported"]
    print(f"{len(found)} PDFs, {len(scored)} with answers, {len(imported)} imported")
    right = sum(r["number"] for r in imported)
    print(f"number right {right}, wrong {len(imported) - right}")
    print(f"total  right {sum(r['total'] is True for r in imported)}, "
          f"wrong {sum(r['total'] is False for r in imported)}, "
          f"not found {sum(r['total'] == 'none' for r in imported)}")
    for reason, n in Counter(r["detail"][:70] for r in scored if r["outcome"] == "refused").most_common(6):
        print(f"  refused {n}: {reason}")
    if args.out:
        args.out.write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
