# backend/app/files/__init__.py
"""Any file can be dropped: type detection, text extraction, the file_card tile and the model tools."""

from fastapi import APIRouter

from app.files.preview.routes import router as preview_router
from app.files.tools import register_file_tools
from app.files.upload import router as upload_router

router = APIRouter()
router.include_router(upload_router)
router.include_router(preview_router)

__all__ = ["register_file_tools", "router"]
