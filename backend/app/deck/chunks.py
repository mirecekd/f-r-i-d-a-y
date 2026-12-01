# backend/app/deck/chunks.py
"""Passage index of stored file text (FTS5 table file_chunks): ~800 character chunks with 100 overlap, 200 per file."""

import sqlite3

from app.deck import db

CHUNK = 800
OVERLAP = 100
MAX_CHUNKS = 200


def split(text: str) -> list[str]:
    """Overlapping chunks of the text; whitespace-only chunks are dropped; at most MAX_CHUNKS."""
    step = CHUNK - OVERLAP
    out = [text[i : i + CHUNK] for i in range(0, len(text), step)]
    return [c for c in out[:MAX_CHUNKS] if c.strip()]


def _has_table(conn: sqlite3.Connection) -> bool:
    if not db.has_fts(conn):
        return False
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'file_chunks'").fetchone() is not None


def index_file(file_id: str, text: str) -> int:
    """Replace the chunks of one file; returns the chunk count (0 when FTS is off)."""
    chunks = split(text)
    with db.write() as conn:
        if not _has_table(conn):
            return 0
        conn.execute("DELETE FROM file_chunks WHERE file_id = ?", (file_id,))
        conn.executemany(
            "INSERT INTO file_chunks (file_id, chunk_no, text) VALUES (?, ?, ?)",
            [(file_id, n, c) for n, c in enumerate(chunks)],
        )
        conn.execute("INSERT OR REPLACE INTO file_chunk_state (file_id, chunks) VALUES (?, ?)", (file_id, len(chunks)))
    return len(chunks)


def drop_file(file_id: str) -> None:
    with db.write() as conn:
        if _has_table(conn):
            conn.execute("DELETE FROM file_chunks WHERE file_id = ?", (file_id,))
            conn.execute("DELETE FROM file_chunk_state WHERE file_id = ?", (file_id,))


def indexed_ids() -> set[str]:
    with db.read() as conn:
        if not _has_table(conn):
            return set()
        return {r[0] for r in conn.execute("SELECT file_id FROM file_chunk_state")}


def match(words: list[str], limit: int) -> list[tuple[str, int, str, float]]:
    """(file_id, chunk_no, text, bm25) of chunks holding every word as a prefix, best first. Words are quoted tokens."""
    if not words:
        return []
    query = " ".join('"' + w.replace('"', "") + '"*' for w in words)
    with db.read() as conn:
        if not _has_table(conn):
            return []
        rows = conn.execute(
            "SELECT file_id, chunk_no, text, bm25(file_chunks) FROM file_chunks WHERE file_chunks MATCH ? "
            "ORDER BY bm25(file_chunks) LIMIT ?",
            (query, limit),
        ).fetchall()
    return [(r[0], int(r[1]), r[2], float(r[3])) for r in rows]
