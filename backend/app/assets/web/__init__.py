# backend/app/assets/web/__init__.py
"""Web model catalogs: Friday searches public 3D catalogs listed in sources.json, imports one model into the data directory and places it."""

from app.assets.web.search import WebSearch, search_web

__all__ = ["WebSearch", "search_web"]
