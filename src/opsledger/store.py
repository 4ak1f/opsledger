"""SQLite storage. Uploaded files are kept as received; results are recomputed from them."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .extract import Document, extract

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, po TEXT, name TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS decisions (po TEXT, issue TEXT, decision TEXT, note TEXT,
  at TEXT DEFAULT CURRENT_TIMESTAMP);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._run(SCHEMA, script=True)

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
        self._run("INSERT INTO files (po, name, data) VALUES (?, ?, ?)", (document.po_number, name, data))
        return document

    def orders(self) -> list[str]:
        return [row["po"] for row in self._run("SELECT DISTINCT po FROM files ORDER BY po")]

    def documents(self, po: str) -> list[Document]:
        rows = self._run("SELECT name, data FROM files WHERE po = ? ORDER BY id", (po,))
        return [extract(row["name"], row["data"]) for row in rows]

    def decide(self, po: str, issue: str, decision: str, note: str) -> None:
        self._run(
            "INSERT INTO decisions (po, issue, decision, note) VALUES (?, ?, ?, ?)",
            (po, issue, decision, note),
        )

    def decisions(self, po: str) -> dict[str, dict[str, str]]:
        """Latest decision per issue; earlier ones stay in the table as history."""
        rows = self._run("SELECT issue, decision, note, at FROM decisions WHERE po = ? ORDER BY rowid", (po,))
        return {row["issue"]: {key: row[key] for key in ("decision", "note", "at")} for row in rows}
