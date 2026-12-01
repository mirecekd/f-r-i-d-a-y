# backend/app/files/ops/__init__.py
"""File operations without visualisation (search across contents, export, convert, batch) as model tools."""

from app.files.ops.tools import register_file_ops_tools

__all__ = ["register_file_ops_tools"]
