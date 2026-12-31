"""Start the local server, or a worker that only reads queued files."""

import argparse
import os
import time

import uvicorn

from .app import create_app
from .store import Store


def main() -> None:
    parser = argparse.ArgumentParser(prog="opsledger")
    parser.add_argument(
        "--db", default=os.environ.get("OPSLEDGER_DATABASE_URL", "opsledger.db"),
        help="a file for SQLite, or a postgresql:// address",
    )
    parser.add_argument("--port", type=int, default=8000)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--worker", action="store_true", help="only read queued files")
    group.add_argument("--no-worker", action="store_true", help="serve only; workers run elsewhere")
    args = parser.parse_args()
    if not args.worker:
        uvicorn.run(create_app(args.db, work=not args.no_worker), host="127.0.0.1", port=args.port)
        return
    store = Store(args.db)
    print("Waiting for files. Press Ctrl+C to stop.")
    try:
        while True:
            if not store.work_one():
                time.sleep(1)
    except KeyboardInterrupt:
        pass
