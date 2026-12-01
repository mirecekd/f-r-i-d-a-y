# backend/app/files/preview/backfill.py
"""One-shot, in a thread: previews for files stored before previews existed (flag `preview_done` in the sidecar)."""

import logging
import threading

from app.deck import db
from app.files import store
from app.files.preview.stored import write_preview

log = logging.getLogger("friday.preview")
LIMIT = 500
_started: set[str] = set()
_lock = threading.Lock()


def ensure_started() -> threading.Thread | None:
    """Start the backfill once per data directory; returns the thread (None when it already ran)."""
    key = str(db.db_path())
    with _lock:
        if key in _started:
            return None
        _started.add(key)
    thread = threading.Thread(target=run, name="file-preview-backfill", daemon=True)
    thread.start()
    return thread


def run() -> int:
    """Render every stored file without the flag; returns how many were done. Never raises."""
    done = 0
    try:
        for meta in store.list_files(LIMIT):
            if meta.get("preview_done"):
                continue
            try:
                text = store.text_of(meta["id"])
            except OSError:
                text = ""
            url = write_preview(meta, text)
            if url:
                _set_thumb(meta["id"], url)
                done += 1
    except Exception as e:
        log.warning("preview backfill failed: %s: %s", type(e).__name__, e)
    return done


def _set_thumb(file_id: str, url: str) -> None:
    with db.write() as conn:
        conn.execute("UPDATE items SET thumb_url = ? WHERE type = 'file' AND ref_id = ?", (url, file_id))
