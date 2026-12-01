# backend/app/files/edit/__init__.py
"""edit_file: deterministic, validated edits of stored files; the result is always a NEW file."""

from app.files.edit.tools import register_edit_tools

__all__ = ["register_edit_tools"]
