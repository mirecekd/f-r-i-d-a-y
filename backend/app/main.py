# backend/app/main.py
"""Friday backend: serves the built frontend and the /ws event channel."""

import json
import logging
import os
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.agent_wiring import AgentSession
from app.assets import router as assets_router
from app.conversation import new_conversation
from app.entities.messages import KINDS as ENTITY_MESSAGES
from app.entities.messages import handle_entity_message
from app.files import router as files_router
from app.mcp import api_router as mcp_router
from app.memory.handlers import memory_search, show_memory_graph
from app.memory.warm import lifespan
from app.recordings import router as recordings_router
from app.scene import SceneStore
from app.scene_demo import DEMO_CAMERA, demo_objects
from app.scene_move import KIND as SCENE_MOVE
from app.scene_move import handle_scene_move
from app.stop import StopController
from app.views_demo import sample_views
from app.vision import router as vision_router
from app.voice import ToolRegistry, VoiceBridge
from app.workshop.messages import KINDS as WORKSHOP_MESSAGES
from app.workshop.messages import handle_workshop_message

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("friday")

VERSION = os.getenv("FRIDAY_VERSION") or __version__
STATIC = Path(os.getenv("STATIC_DIR", Path(__file__).parent.parent / "static"))

app = FastAPI(title="Friday", lifespan=lifespan)
scene = SceneStore()
tool_registry = ToolRegistry()  # hook: MCP / Hermes / artist tools register here
app.include_router(vision_router)
app.include_router(files_router)
app.include_router(mcp_router)
app.include_router(assets_router)
app.include_router(recordings_router)


@app.get("/health")
async def health():
    return {"ok": True, "version": VERSION}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await ws.send_json({"t": "hello", "version": VERSION, "models": {}})
    await ws.send_json({"t": "scene_full", "objects": scene.objects()})
    await ws.send_json({"t": "state", "state": "idle"})
    # AgentSession owns the per-connection registry: Friday tools + `draw` close over this ws
    agent = AgentSession(scene, ws.send_json, tool_registry)
    await agent.send_models()
    voice = VoiceBridge(ws.send_json, ws.send_bytes, agent.registry, agent.approvals)
    stopper = StopController(ws.send_json, agent, voice)
    stopper.start_monitor()
    try:
        while True:
            frame = await ws.receive()
            if frame["type"] == "websocket.disconnect":
                break
            if frame.get("bytes"):
                if voice.active:
                    await voice.send_audio(frame["bytes"])
            elif frame.get("text"):
                await handle(ws, json.loads(frame["text"]), voice, agent, stopper)
    except WebSocketDisconnect:
        pass
    finally:
        await stopper.close()
        await voice.stop()
        await agent.close()


async def handle(ws: WebSocket, msg: dict, voice: VoiceBridge, agent: AgentSession, stopper: StopController) -> None:
    kind = msg.get("t")
    if kind == "ping":
        await ws.send_json({"t": "pong"})
    elif kind == "stop":
        await stopper.stop()
    elif kind == "new_conversation":
        await new_conversation(msg, ws.send_json, scene, agent, voice, stopper)
    elif kind == "voice_start":
        await voice.start()
    elif kind == "voice_stop":
        await voice.stop()
    elif kind == "audio_profile":
        if not voice.set_audio_profile(msg.get("profile")):
            await ws.send_json({"t": "error", "message": "audio_profile must be speaker or headphones"})
    elif kind == "chat" and voice.active:
        await voice.send_text(str(msg.get("text", "")))
    elif kind == "chat":
        agent.chat(str(msg.get("text", "")))
    elif kind in ("frame", "frames_stop"):
        await voice.frames.handle(msg)
    elif kind == "confirm":
        agent.approvals.resolve(msg)
    elif kind in ("file_upload", "image_upload"):
        await agent.files.on_upload(msg, voice.send_context if voice.active else None)
    elif kind == "image_to_scene":
        await agent.vision.on_image_to_scene(msg)
    elif kind in ENTITY_MESSAGES:
        await handle_entity_message(ws.send_json, agent, msg)
    elif kind == "set_model":
        await agent.set_model(msg, voice.active)
    elif kind == "set_language":
        await agent.set_language(msg, voice.active)
    elif kind == "set_voice":
        await agent.set_voice(msg, voice.active)
    elif kind == "set_thinking":
        await agent.set_thinking(msg, voice.active)
    elif kind == "demo" and os.getenv("FRIDAY_DEMO") == "1" and msg.get("what") == "views":
        for v in sample_views():
            await ws.send_json(v)
    elif kind == "show_memory_graph":
        await show_memory_graph(ws.send_json, msg)
    elif kind == "memory_search":
        await memory_search(ws.send_json, msg)
    elif isinstance(kind, str) and kind.startswith("deck_"):
        await agent.deck.handle(msg)
    elif kind in WORKSHOP_MESSAGES:
        await handle_workshop_message(agent.workshop, msg)
    elif kind == "assets_credits":
        await agent.assets.on_message(msg)
    elif kind == "web_add":
        await agent.web.on_message(msg)
    elif kind in ("undo", "redo"):
        await agent.undo.on_message(msg)
    elif kind == SCENE_MOVE:
        await handle_scene_move(ws.send_json, agent, msg)
    elif kind == "select":
        scene.select(msg.get("ids", []))
    elif kind == "demo" and os.getenv("FRIDAY_DEMO") == "1" and msg.get("what") == "scene":
        scene.apply([{"op": "clear"}, *({"op": "add", "obj": o} for o in demo_objects())])
        await ws.send_json({"t": "scene_full", "objects": scene.objects()})
        await ws.send_json({"t": "scene", "ops": [DEMO_CAMERA]})
    else:
        await ws.send_json({"t": "error", "message": f"unknown message type: {kind}"})


if STATIC.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")
    # Hand-gesture model (downloaded by scripts/fetch-gesture-model.sh, not part of the repo): served only when present.
    if (STATIC / "models").is_dir():
        app.mount("/models", StaticFiles(directory=STATIC / "models"), name="models")

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")
