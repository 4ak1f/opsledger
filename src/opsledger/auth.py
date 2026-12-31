"""Passwords and the tamper-evident log."""

import hashlib
import hmac
import json
import secrets

ROLES = ("clerk", "manager")
SESSION_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def entry_hash(previous: str, at: str, who: str, action: str, detail: str) -> str:
    """Each log entry is sealed with the one before it, so editing or removing one shows."""
    return hashlib.sha256(json.dumps([previous, at, who, action, detail]).encode()).hexdigest()
