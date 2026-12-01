# backend/app/files/extras.py
"""One entry point for the tools that make NEW files from stored ones: edit_file, ocr_image, transcribe_audio."""

from collections.abc import Callable

from app.files.edit import register_edit_tools
from app.files.transcribe import register_transcribe_tools
from app.voice.tools import ToolRegistry


def register_derived_file_tools(registry: ToolRegistry, model_for: Callable[[], str]) -> None:
    register_edit_tools(registry)
    register_transcribe_tools(registry, model_for)
