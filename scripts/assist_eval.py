"""Does a small local model help where the fixed rules fail? Measured on the VRDU invoices.

    python scripts/assist_eval.py vrdu/ad-buy-form model.gguf 40     (needs llama-cpp-python)

Takes documents from the test split that the rules could not reconcile with their stated total.
"""

import gzip
import json
import pickle
import random
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from adbuy import SPLIT, truth
from llama_cpp import Llama

from opsledger import extract as E
from opsledger.lines import adds_up
from opsledger.reader import ExtractError


def amounts(items: tuple) -> Counter:
    return Counter(Decimal(i.amount if i.amount is not None else 0).quantize(Decimal("0.01")) for i in items)


def read(name: str, rows: list, ask=None) -> tuple:
    try:
        return E.from_rows(name, rows, ask).items
    except ExtractError:
        return ()


def main() -> None:
    folder, weights, count = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    names = json.loads((folder / "few_shot-splits" / SPLIT).read_text())["test"]
    with gzip.open(folder / "main" / "dataset.jsonl.gz", "rt") as handle:
        records = {r["filename"]: r for r in map(json.loads, handle)}
    pool = []
    for name in names:
        rows = pickle.loads((folder / "cache" / f"{name[:-4]}.pickle").read_bytes())  # written by adbuy.py
        if isinstance(rows, str) or not truth(records[name])["lines"]:
            continue
        total = E.stated_total(rows)
        if total is not None and not adds_up(list(read(name, rows)), total):
            pool.append((name, rows))
    print(f"{len(pool)} test documents have a total the rules could not reconcile")
    random.seed(1)
    sample = random.sample(pool, min(count, len(pool)))
    model = Llama(model_path=weights, n_ctx=8192, n_threads=2, verbose=False)

    def ask(text: str) -> str:
        if len(model.tokenize(text.encode())) > 7600:
            return ""
        reply = model.create_chat_completion(
            [{"role": "user", "content": text}], temperature=0, max_tokens=300
        )
        return reply["choices"][0]["message"]["content"]

    before = after = labelled = read_before = read_after = helped = 0
    started = time.time()
    for name, rows in sample:
        want = Counter(truth(records[name])["lines"])
        old, new = amounts(read(name, rows)), amounts(read(name, rows, ask))
        labelled += sum(want.values())
        before, after = before + sum((old & want).values()), after + sum((new & want).values())
        read_before, read_after = read_before + sum(old.values()), read_after + sum(new.values())
        helped += new != old
    seconds = (time.time() - started) / len(sample)
    print(f"sample {len(sample)}: the model's choice was accepted on {helped}")
    print(f"rules alone: {before} of {labelled} lines found, {before} of {read_before} read were right")
    print(f"with model:  {after} of {labelled} lines found, {after} of {read_after} read were right")
    print(f"{seconds:.0f} seconds per document")


if __name__ == "__main__":
    main()
