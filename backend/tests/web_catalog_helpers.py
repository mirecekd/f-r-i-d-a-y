# backend/tests/web_catalog_helpers.py
"""Fake Wikimedia Commons answers and a Net with scripted hops for the web model catalog tests."""

import io
import json
import struct
import zipfile

from web_helpers import PUBLIC_IP, FakeNet, http_answer, resolver

from app.assets.web.http import Net

COMMONS, UPLOAD = "commons.wikimedia.org", "upload.wikimedia.org"
GLB = b"glTF" + struct.pack("<II", 2, 40) + b"x" * 32
STL = struct.pack("<80sI", b"h", 1) + b"\x00" * 50
BIN = "application/octet-stream"


def page(title: str, lic: str = "cc-by-4.0", size: int = 1000, url: str | None = None, artist: str = "A. Author") -> dict:
    ext = title.rpartition(".")[2]
    return {"title": f"File:{title}", "imageinfo": [{
        "url": url or f"https://{UPLOAD}/wikipedia/commons/a/ab/{title.replace(' ', '_')}?utm_source=x", "size": size,
        "thumburl": "https://upload.wikimedia.org/t.png", "extmetadata": {
            "License": {"value": lic}, "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0"},
            "Artist": {"value": f'<a href="x">{artist}</a>'}, "ObjectName": {"value": title.removesuffix("." + ext)}}}]}


def api(*pages: dict) -> bytes:
    return http_answer(200, "application/json", json.dumps({"query": {"pages": list(pages)}}).encode())


def zip_of(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def net_of(*answers: bytes) -> tuple[Net, FakeNet]:
    fake = FakeNet(list(answers))
    return Net(resolver({COMMONS: [PUBLIC_IP], UPLOAD: [PUBLIC_IP], "evil.example": [PUBLIC_IP]}), fake.factory), fake
