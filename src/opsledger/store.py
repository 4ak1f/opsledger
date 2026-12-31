"""SQLite storage. Uploaded files are kept as received; results are recomputed from them."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .extract import Document, extract

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY AUTOINCREMENT, po TEXT, name TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS decisions (po TEXT, issue TEXT, decision TEXT, note TEXT,
  at TEXT DEFAULT CURRENT_TIMESTAMP, seen TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS links (po TEXT, billed_sku TEXT, po_sku TEXT, PRIMARY KEY (po, billed_sku));
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._read: dict[int, Document] = {}  # reading a scan is slow, so keep the result
        self._run(SCHEMA, script=True)
        if "seen" not in {row["name"] for row in self._run("PRAGMA table_info(decisions)")}:
            self._run("ALTER TABLE decisions ADD COLUMN seen TEXT DEFAULT ''")

    def _run(self, sql: str, args: tuple[object, ...] = (), script: bool = False) -> list[sqlite3.Row]:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row
            with connection:
                if script:
                    connection.executescript(sql)
                    return []
                return connection.execute(sql, args).fetchall()

    def add(self, name: str, data: bytes) -> Document:
        document = extract(name, data)
        same = self._run("SELECT 1 FROM files WHERE name = ? AND data = ?", (name, data))
        if not same:
            sql = "INSERT INTO files (po, name, data) VALUES (?, ?, ?)"
            self._run(sql, (document.po_number, name, data))
        return document

    def orders(self) -> list[str]:
        return [row["po"] for row in self._run("SELECT DISTINCT po FROM files ORDER BY po")]

    def documents(self, po: str) -> list[tuple[int, str, Document]]:
        found = []
        for row in self._run("SELECT id, name FROM files WHERE po = ? ORDER BY id", (po,)):
            if row["id"] not in self._read:
                data = self._run("SELECT data FROM files WHERE id = ?", (row["id"],))[0]["data"]
                self._read[row["id"]] = extract(row["name"], data)
            found.append((row["id"], row["name"], self._read[row["id"]]))
        return found

    def file(self, file_id: int) -> tuple[str, bytes] | None:
        rows = self._run("SELECT name, data FROM files WHERE id = ?", (file_id,))
        return (rows[0]["name"], rows[0]["data"]) if rows else None

    def remove(self, file_id: int) -> bool:
        if not self.file(file_id):
            return False
        self._run("DELETE FROM files WHERE id = ?", (file_id,))
        self._read.pop(file_id, None)
        return True

    def decide(self, po: str, issue: str, decision: str, note: str, seen: str) -> None:
        self._run(
            "INSERT INTO decisions (po, issue, decision, note, seen) VALUES (?, ?, ?, ?, ?)",
            (po, issue, decision, note, seen),
        )

    def history(self, po: str) -> list[dict[str, str]]:
        """Every decision ever made, oldest first. Nothing is overwritten."""
        sql = "SELECT issue, decision, note, at, seen FROM decisions WHERE po = ? ORDER BY rowid"
        return [dict(row) for row in self._run(sql, (po,))]

    def link(self, po: str, billed_sku: str, po_sku: str) -> None:
        self._run("INSERT OR REPLACE INTO links VALUES (?, ?, ?)", (po, billed_sku, po_sku))

    def unlink(self, po: str, billed_sku: str) -> None:
        self._run("DELETE FROM links WHERE po = ? AND billed_sku = ?", (po, billed_sku))

    def links(self, po: str) -> dict[str, str]:
        rows = self._run("SELECT billed_sku, po_sku FROM links WHERE po = ?", (po,))
        return {row["billed_sku"]: row["po_sku"] for row in rows}
