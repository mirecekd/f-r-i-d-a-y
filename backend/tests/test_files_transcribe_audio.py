# backend/tests/test_files_transcribe_audio.py
"""transcribe_audio with a fake google-genai client (no network, no real model)."""

import asyncio

import pytest

from app.files import store
from app.files.transcribe import audio
from tests.file_helpers import pdf_bytes
from tests.files_audio_fakes import fake_gemini, wav_bytes
from tests.files_transcribe_helpers import make_tools_for, put_file


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def tools_for(monkeypatch):
    return make_tools_for(monkeypatch)


def test_transcribe_audio_sends_bytes_and_prompt_and_stores_transcript(tools_for, monkeypatch):
    build, _ = tools_for
    sink = fake_gemini(monkeypatch)
    wav = wav_bytes()
    src = put_file("talk.wav", wav)
    assert src["kind"] == "audio"
    out = run(build().tools["transcribe_audio"].handler({"file_id": src["id"], "language": "cs"}))
    part, prompt = sink["contents"]
    assert part.inline_data.data == wav and part.inline_data.mime_type == "audio/wav"
    assert "[mm:ss]" in prompt and "speaker labels" in prompt
    assert "language is cs" in prompt and "do not translate" in prompt
    assert sink["model"] == audio.FALLBACK_MODEL  # the pinned test model is not a known Gemini model
    assert out["ok"] and out["name"] == "talk-transcript.txt" and "Hello there" in out["content"]
    saved = store.load(out["file_id"])
    assert saved and saved["parent"] == src["id"] and saved["provenance"] == "transcript"
    again = run(build().tools["transcribe_audio"].handler({"file_id": src["id"]}))
    assert again["reused"] and again["file_id"] == out["file_id"]


def test_transcribe_audio_wrong_kind_and_unknown_are_refused(tools_for, monkeypatch):
    build, _ = tools_for
    fake_gemini(monkeypatch)
    reg = build()
    assert "not pdf" in run(reg.tools["transcribe_audio"].handler({"file_id": put_file("a.pdf", pdf_bytes(1))["id"]}))["error"]
    assert "not text" in run(reg.tools["transcribe_audio"].handler({"file_id": put_file("a.txt", b"hi")["id"]}))["error"]
    assert "unknown" in run(reg.tools["transcribe_audio"].handler({"file_id": "nope"}))["error"]


def test_audio_duration_and_size_caps_and_no_speech(tools_for, monkeypatch):
    build, _ = tools_for
    fake_gemini(monkeypatch)
    with pytest.raises(audio.AudioRefused, match="31 minutes"):
        audio.check_limits(wav_bytes(31 * 60, rate=100))
    audio.check_limits(wav_bytes(29 * 60, rate=100))
    with pytest.raises(audio.AudioRefused, match="40 MB"):
        audio.check_limits(b"ID3" + b"\0" * audio.MAX_BYTES)
    long = put_file("long.wav", wav_bytes(31 * 60, rate=100))
    assert "30 minutes" in run(build().tools["transcribe_audio"].handler({"file_id": long["id"]}))["error"]
    fake_gemini(monkeypatch, "[NO SPEECH]")
    quiet = run(build().tools["transcribe_audio"].handler({"file_id": put_file("q.wav", wav_bytes())["id"]}))
    assert quiet["speech_found"] is False


def test_large_audio_goes_through_the_files_api_and_is_deleted(monkeypatch):
    sink = fake_gemini(monkeypatch)
    raw = b"ID3" + b"\0" * (audio.INLINE_MAX + 10)
    monkeypatch.setattr(audio.catalog, "provider_of", lambda m: "gemini")
    model, text = run(audio.transcribe_bytes(raw, "audio/mp3", None, "gemini-test"))
    assert sink["uploaded"] == len(raw) and sink["deleted"] == "files/1" and text.startswith("[00:00]")
    assert sink["contents"][0].name == "files/1" and model == "gemini-test"


def test_audio_mime_sniffing():
    assert audio.audio_mime(b"fLaC....") == "audio/flac" and audio.audio_mime(wav_bytes()) == "audio/wav"
    assert audio.audio_mime(b"OggS....") == "audio/ogg" and audio.audio_mime(b"\0\0\0\x20ftypM4A ") == "audio/mp4"
