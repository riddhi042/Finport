import os
import sqlite3
from contextlib import contextmanager

DEFAULT_DB_PATH = "data/crossborder.db"


def db_path():
    return os.getenv("DATABASE_PATH", "").strip() or DEFAULT_DB_PATH


@contextmanager
def conn():
    """Open the SQLite database, commit on success, roll back on error, always close."""
    path = db_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    c = sqlite3.connect(path, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()
