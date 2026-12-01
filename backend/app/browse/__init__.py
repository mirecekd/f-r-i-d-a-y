# backend/app/browse/__init__.py
"""browse_task: a Gemini Computer Use model operates an isolated headless browser; the frames stream into a Friday window."""

from app.browse.guard import enabled
from app.browse.tools import register_browse_tools

__all__ = ["enabled", "register_browse_tools"]
