import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.RLock()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = root / "library.sqlite3"
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, title TEXT, markdown TEXT, updated TEXT)"
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, id: str, title: str, markdown: str):
        with self.lock:
            with self.connect() as db:
                db.execute(
                    "INSERT OR REPLACE INTO documents VALUES (?, ?, ?, ?)",
                    (id, title, markdown, datetime.now(UTC).isoformat()),
                )
            # Atomic, human-readable autosave alongside the local library.
            folder = self.root / "transcripts"
            folder.mkdir(exist_ok=True)
            temp = folder / f"{id}.tmp"
            temp.write_text(markdown, encoding="utf-8")
            temp.replace(folder / f"{id}.md")

    def list(self):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT id, title, updated FROM documents ORDER BY updated DESC"
                )
            ]

    def get(self, id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM documents WHERE id=?", (id,)).fetchone()
            return dict(row) if row else None

    def delete(self, id):
        with self.lock:
            with self.connect() as db:
                db.execute("DELETE FROM documents WHERE id=?", (id,))
            (self.root / "transcripts" / f"{id}.md").unlink(missing_ok=True)
