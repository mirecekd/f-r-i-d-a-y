# backend/tests/files_transcribe_helpers.py
"""Shared builders of the OCR and audio tests: stored files and images, and a tool registry with a fake llm."""

from typing import Any

from app.agent import llm
from app.files import store
from app.files.extract import extract
from app.files.tools import register_file_tools
from app.files.transcribe import tools as t_tools
from app.scene import SceneStore
from app.tools_friday.ctx import Ctx
from app.vision import store as image_store
from app.vision.images import inspect_image
from app.vision.service import VisionService
from app.voice.tools import ToolRegistry
from tests.vision_helpers import png_bytes


def put_file(name: str, raw: bytes) -> dict:
    return store.save(raw, name, extract(raw, name))


def put_image(name: str = "scan.png") -> dict:
    raw = png_bytes()
    return image_store.save(raw, name, inspect_image(raw, "image/png"))


def make_tools_for(monkeypatch):
    """(build, calls): build(reply) installs a fake llm.chat answering `reply` and returns the tool registry."""
    calls: list[dict[str, Any]] = []

    def build(reply: str = "Line one\nLine two") -> ToolRegistry:
        async def fake_chat(model, messages, tool_defs, on_delta=None):
            calls.append({"model": model, "messages": messages})
            return {"text": reply, "tool_calls": []}

        monkeypatch.setattr(llm, "chat", fake_chat)

        async def emit(m):
            pass

        reg = ToolRegistry()
        ctx = Ctx(SceneStore(), emit)
        register_file_tools(reg, ctx, VisionService(ctx, lambda: "m"), lambda: "pinned")
        t_tools.register_transcribe_tools(reg, lambda: "pinned")
        return reg

    return build, calls
