# backend/app/assets/web/magic.py
"""Format checks by content, never by name: the first bytes must really be the claimed 3D format."""

import json
import struct

TEXT_PROBE = 65536


def is_glb(body: bytes) -> bool:
    return len(body) >= 20 and body[:4] == b"glTF" and struct.unpack("<I", body[4:8])[0] in (1, 2)


def is_gltf(body: bytes) -> bool:
    """A self-contained glTF JSON: it must have `asset` and no external buffer or image files."""
    try:
        doc = json.loads(body)
    except ValueError:
        return False
    if not isinstance(doc, dict) or not isinstance(doc.get("asset"), dict):
        return False
    refs = [*doc.get("buffers", []), *doc.get("images", [])]
    return all(isinstance(r, dict) and str(r.get("uri", "data:")).startswith("data:") for r in refs)


def is_stl(body: bytes) -> bool:
    if len(body) >= 84 and len(body) == 84 + 50 * struct.unpack("<I", body[80:84])[0]:
        return True  # binary STL: header 80 + count 4 + 50 bytes per triangle
    head = body[:TEXT_PROBE]
    return body.lstrip()[:5].lower() == b"solid" and b"facet" in head and b"\x00" not in head


def is_obj(body: bytes) -> bool:
    head = body[:TEXT_PROBE]
    if b"\x00" in head:
        return False
    try:
        lines = head.decode("utf-8", "ignore").splitlines()
    except ValueError:
        return False
    return any(line.startswith("v ") for line in lines)


def is_ply(body: bytes) -> bool:
    return body[:4] in (b"ply\n", b"ply\r")


CHECKS = {"glb": is_glb, "gltf": is_gltf, "stl": is_stl, "obj": is_obj, "ply": is_ply}


def sniff(body: bytes) -> str | None:
    """The format the content really is, or None. Binary STL is tested before text formats."""
    for ext in ("glb", "ply", "gltf", "stl", "obj"):
        if CHECKS[ext](body):
            return ext
    return None
