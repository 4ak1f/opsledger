"""Give OpsLedger every file in a folder of real documents and record what happens to each.

    python scripts/corpus.py FOLDER [--out results.json] [--limit N]

Each file is read in its own process with 2 GB of memory and a time limit, as an upload would be, then
matched and shown the way the screen shows it. A file may be read or refused with a reason. A crash, a
hang or running out of memory is a failure, and makes the exit status 1. Linux and macOS only.
"""

import argparse
import json
import multiprocessing
import os
import resource
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from opsledger import pages
from opsledger.extract import ExtractError, extract
from opsledger.intake import KINDS, MAX_BYTES
from opsledger.match import compare, match

SECONDS = 180
MEMORY = 2 * 1024**3


def _read(path: Path, send: Any) -> None:
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    try:
        data = path.read_bytes()
        try:
            document = extract(path.name, data)
        except ExtractError as error:
            send.send(("refused", str(error).removeprefix(f"{path.name}: ")))
            return
        match([document])
        compare([document])
        pages.lines(path.name, data)
        pages.picture(path.name, data, 1)
        send.send(("read", f"{document.kind}, {len(document.items)} lines"))
    except BaseException as error:  # exactly what this script is looking for
        send.send(("crash", f"{type(error).__name__}: {error}"[:200]))


def one(path: Path) -> dict[str, Any]:
    if path.stat().st_size > MAX_BYTES:
        return {"file": path.name, "outcome": "refused", "detail": "over 5 MB", "seconds": 0.0}
    receive, send = multiprocessing.Pipe(duplex=False)
    child = multiprocessing.get_context("fork").Process(target=_read, args=(path, send))
    started = time.perf_counter()
    child.start()
    send.close()
    if receive.poll(SECONDS):
        try:
            outcome, detail = receive.recv()
        except EOFError:
            child.join()
            outcome, detail = "crash", f"process died with code {child.exitcode}"
    else:
        outcome, detail = "hang", f"still reading after {SECONDS}s"
        child.kill()
    child.join()
    seconds = round(time.perf_counter() - started, 2)
    return {"file": path.name, "outcome": outcome, "detail": detail, "seconds": seconds}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    files = sorted(p for p in args.folder.rglob("*") if p.is_file() and p.suffix.lower() in KINDS)
    files = files[: args.limit]
    found = []
    with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
        for number, result in enumerate(pool.map(one, files), start=1):
            found.append(result)
            if number % 25 == 0 or result["outcome"] in ("crash", "hang"):
                progress = f"{number}/{len(files)} {result['file']} {result['outcome']}"
                print(progress, file=sys.stderr, flush=True)
    counts = Counter(r["outcome"] for r in found)
    times = sorted(r["seconds"] for r in found) or [0]
    print(f"{len(found)} files: {dict(counts)}; median {times[len(times) // 2]}s, slowest {times[-1]}s")
    for reason, n in Counter(r["detail"][:70] for r in found if r["outcome"] == "refused").most_common(6):
        print(f"  refused {n}: {reason}")
    failed = [r for r in found if r["outcome"] in ("crash", "hang")]
    for r in failed:
        print(f"  FAIL {r['file']}: {r['outcome']} {r['detail']}")
    if args.out:
        args.out.write_text(json.dumps(found, indent=1), encoding="utf-8")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
