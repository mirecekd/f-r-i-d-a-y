# backend/tests/files_audio_fakes.py
"""A fake google-genai client and WAV maker for the audio transcription tests."""

import io
import struct
import wave
from typing import Any

from app.files.transcribe import audio


def wav_bytes(seconds: float = 1.0, rate: int = 8000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))
    return out.getvalue()


class FakeModels:
    def __init__(self, sink: dict[str, Any], text: str):
        self.sink, self.text = sink, text

    async def generate_content(self, model, contents):
        self.sink.update(model=model, contents=contents)

        class Reply:
            pass

        r = Reply()
        r.text = self.text  # type: ignore[attr-defined]
        return r


class FakeFiles:
    def __init__(self, sink: dict[str, Any]):
        self.sink = sink

    async def upload(self, file, config):
        self.sink["uploaded"] = len(file.getvalue())

        class Up:
            name, state = "files/1", "ACTIVE"

        return Up()

    async def get(self, name):
        raise AssertionError("not polled when ACTIVE")

    async def delete(self, name):
        self.sink["deleted"] = name


def fake_gemini(monkeypatch, text: str = "[00:00] Hello there") -> dict[str, Any]:
    sink: dict[str, Any] = {}

    class Aio:
        models = FakeModels(sink, text)
        files = FakeFiles(sink)

    class Client:
        aio = Aio()

    monkeypatch.setattr(audio, "make_client", lambda: Client())
    return sink
