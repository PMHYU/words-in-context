from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards (word TEXT PRIMARY KEY, card TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL, question TEXT NOT NULL, word TEXT NOT NULL,
    chosen TEXT, correct INTEGER NOT NULL, unsure INTEGER NOT NULL DEFAULT 0, seconds REAL NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS answers_question ON answers (question);
"""


def default_path(demo: bool = False) -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "WordsInContext" / ("demo.sqlite3" if demo else "progress.sqlite3")


def now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, path: Path | str | None = None):
        path = path or default_path()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def get(self, name: str, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, name: str, value) -> None:
        with self.db:
            self.db.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                            (name, json.dumps(value)))

    def cards(self) -> dict[str, str]:
        return {r["word"]: r["card"] for r in self.db.execute("SELECT word, card FROM cards")}

    def record(self, *, at: datetime, kind: str, question: str, word: str, chosen: str | None, correct: bool,
               unsure: bool, seconds: float, cards: dict[str, str]) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO answers (at, kind, question, word, chosen, correct, unsure, seconds) VALUES (?,?,?,?,?,?,?,?)",
                (at.isoformat(), kind, question, word, chosen, int(correct), int(unsure), seconds))
            self.db.executemany(
                "INSERT INTO cards VALUES (?, ?) ON CONFLICT(word) DO UPDATE SET card = excluded.card", cards.items())

    def answers(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM answers ORDER BY id").fetchall()

    def close(self) -> None:
        self.db.close()
