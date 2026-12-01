# backend/tests/files_edit_helpers.py
"""Shared fixtures of the edit_file tests: a stored-file maker and a `call(meta, ops)` fixture."""

import asyncio

from app.files import store
from app.files.edit import tools as edit_tools
from app.files.extract import extract
from app.scene import SceneStore
from app.tools_friday.ctx import Ctx
from app.vision.service import VisionService
from app.voice.tools import ToolRegistry


def run(coro):
    return asyncio.run(coro)


def put(name: str, raw: bytes) -> dict:
    return store.save(raw, name, extract(raw, name))


def make_edit():
    from app.files.tools import register_file_tools

    async def emit(m):
        pass

    reg = ToolRegistry()
    ctx = Ctx(SceneStore(), emit)
    register_file_tools(reg, ctx, VisionService(ctx, lambda: "m"), lambda: "m")
    edit_tools.register_edit_tools(reg)

    def call(meta: dict, ops, **extra) -> dict:
        return run(reg.tools["edit_file"].handler({"file_id": meta["id"], "ops": ops, **extra}))

    return call


def original(meta: dict) -> bytes:
    path = store.original_path(meta["id"])
    assert path is not None
    return path.read_bytes()
