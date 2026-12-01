# backend/app/files/ops/search.py
"""search_files: passages INSIDE the stored text of dropped files (FTS5 chunks, LIKE-style scan when FTS is off)."""

import threading
from typing import Any

from app.deck import chunks, db, fts
from app.deck.names import fold
from app.files import store
from app.files.ops.snippet import fold_word, folded_with_map, snippet_of

MAX_QUERY = 200
MAX_LIMIT = 8
PER_FILE = 2
SCAN_FILES = 500
BACKFILL_WAIT = 8.0
_jobs: dict[str, "Backfill"] = {}
_jobs_lock = threading.Lock()


class Backfill:
    """One-shot indexing of files stored before the passage index existed; runs in a thread."""

    def __init__(self) -> None:
        self.total = 0
        self.done = 0
        self.thread = threading.Thread(target=self._run, name="file-chunk-backfill", daemon=True)

    def _run(self) -> None:
        try:
            have = chunks.indexed_ids()
            todo = [m["id"] for m in store.list_files(SCAN_FILES) if m["id"] not in have]
            self.total = len(todo)
            for file_id in todo:
                try:
                    chunks.index_file(file_id, store.text_of(file_id))
                except OSError:
                    chunks.index_file(file_id, "")
                self.done += 1
        except Exception:  # an indexing failure must not break the search call
            self.done = self.total

    def progress(self) -> dict[str, Any]:
        return {"total": self.total, "done": self.done, "running": self.thread.is_alive()}


def _backfill() -> Backfill:
    key = str(db.db_path())
    with _jobs_lock:
        job = _jobs.get(key)
        if job is None:
            job = _jobs[key] = Backfill()
            job.thread.start()
    return job


def clean_query(query: object) -> list[str]:
    """At most 8 word tokens of the first 200 characters; punctuation and FTS operators never reach the index."""
    return fts.words_of(str(query or "")[:MAX_QUERY])


def _scan(words: list[str]) -> list[tuple[str, int, str, float]]:
    """Fallback without FTS: chunk the stored text and keep chunks whose folded text holds every word."""
    needles = [fold_word(w) for w in words]
    out: list[tuple[str, int, str, float]] = []
    for meta in store.list_files(SCAN_FILES):
        try:
            text = store.text_of(meta["id"])
        except OSError:
            continue
        for n, chunk in enumerate(chunks.split(text)):
            folded = folded_with_map(chunk)[0]
            if all(x in folded for x in needles):
                out.append((meta["id"], n, chunk, -float(sum(folded.count(x) for x in needles))))
    return sorted(out, key=lambda r: r[3])


def search_files(query: object, kinds: object = None, limit: object = MAX_LIMIT) -> dict[str, Any]:
    words = clean_query(query)
    if not words:
        return {"error": "query needs at least one word"}
    try:
        cap = min(MAX_LIMIT, max(1, int(limit)))  # type: ignore[call-overload]
    except (TypeError, ValueError):
        cap = MAX_LIMIT
    wanted = {fold(k) for k in kinds} if isinstance(kinds, list) else set()
    with db.read() as conn:
        use_fts = db.has_fts(conn)
    progress: dict[str, Any] | None = None
    if use_fts:
        job = _backfill()
        job.thread.join(BACKFILL_WAIT)
        progress = job.progress()
        rows = chunks.match(words, cap * 20)
    else:
        rows = _scan(words)
    hits: list[dict[str, Any]] = []
    per_file: dict[str, int] = {}
    for file_id, chunk_no, text, rank in rows:
        meta = store.load(file_id)
        if meta is None:
            chunks.drop_file(file_id)  # the file is gone: forget its passages
            continue
        if wanted and fold(meta["kind"]) not in wanted:
            continue
        if per_file.get(file_id, 0) >= PER_FILE:
            continue
        per_file[file_id] = per_file.get(file_id, 0) + 1
        snippet, _ = snippet_of(text, words)
        hits.append(
            {
                "file_id": file_id,
                "name": meta["name"],
                "kind": meta["kind"],
                "chunk_no": chunk_no,
                "snippet": snippet,
                "score": round(-rank, 3),
            }
        )
        if len(hits) >= cap:
            break
    out: dict[str, Any] = {
        "ok": True,
        "query": " ".join(words),
        "results": hits,
        "indexed_with": "fts" if use_fts else "scan",
    }
    if progress is not None:
        out["backfill"] = progress
    return out
