# backend/app/files/transcribe/__init__.py
"""ocr_image and transcribe_audio: text read from images and audio, stored as NEW .txt files."""

from app.files.transcribe.tools import register_transcribe_tools

__all__ = ["register_transcribe_tools"]
