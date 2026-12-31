"""Start the local server, or a worker that only reads queued files."""

import argparse
import getpass
import imaplib
import os
import time
from decimal import Decimal
from pathlib import Path

import uvicorn

from . import intake
from .app import create_app
from .store import Store


def main() -> None:
    parser = argparse.ArgumentParser(prog="opsledger")
    parser.add_argument(
        "--db", default=os.environ.get("OPSLEDGER_DATABASE_URL", "opsledger.db"),
        help="a file for SQLite, or a postgresql:// address",
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--inbox", type=Path, help="read any file dropped into this folder")
    parser.add_argument("--approval-limit", type=Decimal, default=Decimal(100),
                        help="largest amount a clerk may approve (default 100)")
    parser.add_argument("--add-user", metavar="NAME", help="add a user or reset their password, then exit")
    parser.add_argument("--role", choices=("clerk", "manager"), default="clerk")
    parser.add_argument("--fetch-mail", action="store_true",
                        help="queue attachments of unread mail, then exit; reads OPSLEDGER_MAIL_HOST, "
                             "OPSLEDGER_MAIL_USER and OPSLEDGER_MAIL_PASSWORD")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--worker", action="store_true", help="only read queued files")
    group.add_argument("--no-worker", action="store_true", help="serve only; workers run elsewhere")
    args = parser.parse_args()
    if args.add_user:
        try:
            Store(args.db).add_user(args.add_user, args.role, getpass.getpass("Password (8 or more): "))
        except ValueError as error:
            parser.error(str(error))
        print(f"Saved {args.add_user} as {args.role}. Signing in is now required.")
        return
    if args.fetch_mail:
        names = ("OPSLEDGER_MAIL_HOST", "OPSLEDGER_MAIL_USER", "OPSLEDGER_MAIL_PASSWORD")
        values = [os.environ.get(name, "") for name in names]
        if not all(values):
            parser.error(f"set {', '.join(names)}")
        try:
            box = intake.open_mailbox(*values)
            print(f"Queued {intake.from_mailbox(Store(args.db), box)} files.")
            box.logout()
        except (OSError, imaplib.IMAP4.error) as error:
            parser.error(f"mailbox: {error}")
        return
    if not args.worker:
        app = create_app(args.db, not args.no_worker, args.inbox, args.approval_limit)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
        return
    store = Store(args.db)
    print("Waiting for files. Press Ctrl+C to stop.")
    try:
        while True:
            if args.inbox:
                intake.from_folder(store, args.inbox)
            if not store.work_one():
                time.sleep(1)
    except KeyboardInterrupt:
        pass
