"""Take in files without anyone uploading them: from a folder, or from a mailbox."""

import email
import imaplib
import time
from email.message import Message
from pathlib import Path

from .reader import IMAGE_SUFFIXES
from .store import Store

KINDS = (".pdf", ".txt", ".csv", *IMAGE_SUFFIXES)
MAX_BYTES = 5 * 1024 * 1024
SETTLED = 2.0  # a file changed more recently than this may still be being written


def from_folder(store: Store, folder: Path, now: float | None = None) -> int:
    """Queue every finished file in the folder, then move it to 'taken' so it is read once."""
    taken = folder / "taken"
    taken.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(folder.iterdir()):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in KINDS:
            continue
        status = path.stat()
        if status.st_size > MAX_BYTES or (now or time.time()) - status.st_mtime < SETTLED:
            continue
        store.enqueue(path.name, path.read_bytes())
        store.record("folder intake", "queued file", path.name)
        path.replace(taken / f"{time.time_ns()}-{path.name}")
        count += 1
    return count


def attachments(message: Message) -> list[tuple[str, bytes]]:
    found = []
    for part in message.walk():
        name = Path((part.get_filename() or "").replace("\\", "/")).name
        data = part.get_payload(decode=True)
        if name.lower().endswith(KINDS) and isinstance(data, bytes) and 0 < len(data) <= MAX_BYTES:
            found.append((name, data))
    return found


def from_mailbox(store: Store, box: imaplib.IMAP4) -> int:
    """Queue the attachments of unread mail in the selected mailbox. Mail is marked read, not moved."""
    _, found = box.search(None, "UNSEEN")
    count = 0
    for number in found[0].split():
        _, parts = box.fetch(number.decode(), "(RFC822)")
        if not parts or not isinstance(parts[0], tuple):
            continue
        message = email.message_from_bytes(parts[0][1])
        for name, data in attachments(message):
            store.enqueue(name, data)
            store.record("mail intake", "queued file", f"{name} from {message.get('From', 'unknown')}")
            count += 1
    return count


def open_mailbox(host: str, user: str, password: str, folder: str = "INBOX") -> imaplib.IMAP4:
    box = imaplib.IMAP4_SSL(host, timeout=30)
    box.login(user, password)
    box.select(folder)
    return box
