# backend/app/assets/web/meshbox.py
"""Bounding box and triangle count of a mesh file (binary and ASCII STL, OBJ, PLY) in the file's own units, without any 3D library."""

import re
import struct
from dataclasses import dataclass

from app.webpages.urlguard import UrlRefused

MAX_TRIANGLES = 12_000_000
_NUM = rb"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_VERTEX = re.compile(rb"^\s*vertex\s+(" + _NUM + rb")\s+(" + _NUM + rb")\s+(" + _NUM + rb")", re.M | re.I)
_OBJ_VERTEX = re.compile(rb"^v\s+(" + _NUM + rb")\s+(" + _NUM + rb")\s+(" + _NUM + rb")", re.M)
_PLY_SIZES = {
    "char": 1,
    "uchar": 1,
    "int8": 1,
    "uint8": 1,
    "short": 2,
    "ushort": 2,
    "int16": 2,
    "uint16": 2,
    "int": 4,
    "uint": 4,
    "int32": 4,
    "uint32": 4,
    "float": 4,
    "float32": 4,
    "double": 8,
    "float64": 8,
}
_PLY_FORMATS = {"float": "f", "float32": "f", "double": "d", "float64": "d"}
_BINARY_TRIANGLE = struct.Struct("<12x9fxx")


@dataclass(frozen=True)
class MeshBox:
    lo: tuple[float, float, float]
    hi: tuple[float, float, float]
    triangles: int

    @property
    def size(self) -> tuple[float, float, float]:
        return (self.hi[0] - self.lo[0], self.hi[1] - self.lo[1], self.hi[2] - self.lo[2])


def _box(points: list[tuple[float, float, float]], triangles: int) -> MeshBox:
    if not points:
        raise UrlRefused("the model has no vertices")
    xs, ys, zs = zip(*points, strict=True)
    return MeshBox((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)), triangles)


def _refuse_oversize(triangles: int) -> None:
    if triangles > MAX_TRIANGLES:
        raise UrlRefused(f"the model has {triangles:,} triangles; the limit is {MAX_TRIANGLES:,}")


def _binary_stl(body: bytes) -> MeshBox:
    count = struct.unpack("<I", body[80:84])[0]
    _refuse_oversize(count)
    if len(body) < 84 + 50 * count:
        raise UrlRefused("the binary STL file is truncated")
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for t in _BINARY_TRIANGLE.iter_unpack(memoryview(body)[84 : 84 + 50 * count]):
        for axis in range(3):
            a, b, c = t[axis], t[3 + axis], t[6 + axis]
            lo[axis] = min(lo[axis], a, b, c)
            hi[axis] = max(hi[axis], a, b, c)
    if count == 0:
        raise UrlRefused("the model has no triangles")
    return MeshBox((lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2]), count)


def _vertices(pattern: re.Pattern[bytes], body: bytes) -> list[tuple[float, float, float]]:
    return [(float(m[1]), float(m[2]), float(m[3])) for m in pattern.finditer(body)]


def _obj(body: bytes) -> MeshBox:
    faces = len(re.findall(rb"^f\s", body, re.M))
    _refuse_oversize(faces)
    return _box(_vertices(_OBJ_VERTEX, body), faces)


def _ply(body: bytes) -> MeshBox:
    end = body.find(b"end_header")
    if end < 0:
        raise UrlRefused("the PLY header is incomplete")
    lines = body[:end].decode("ascii", "ignore").splitlines()
    skip = body.find(b"\n", end) + 1
    layout = next((ln.split()[1] for ln in lines if ln.startswith("format")), "")
    count = next((int(ln.split()[2]) for ln in lines if ln.startswith("element vertex")), 0)
    faces = next((int(ln.split()[2]) for ln in lines if ln.startswith("element face")), 0)
    _refuse_oversize(faces)
    names, sizes, kinds = [], [], []
    in_vertex = False
    for ln in lines:
        parts = ln.split()
        if parts[:1] == ["element"]:
            in_vertex = parts[1] == "vertex"
        elif parts[:1] == ["property"] and in_vertex and len(parts) == 3 and parts[1] in _PLY_SIZES:
            names.append(parts[2])
            sizes.append(_PLY_SIZES[parts[1]])
            kinds.append(_PLY_FORMATS.get(parts[1]))
    if not {"x", "y", "z"} <= set(names):
        raise UrlRefused("the PLY file has no x y z vertices")
    if layout == "ascii":
        rows = [ln.split() for ln in body[skip:].decode("ascii", "ignore").splitlines()[:count]]
        ix = [names.index(a) for a in "xyz"]
        return _box([(float(r[ix[0]]), float(r[ix[1]]), float(r[ix[2]])) for r in rows], faces)
    if layout != "binary_little_endian" or any(kinds[names.index(a)] is None for a in "xyz"):
        raise UrlRefused("this PLY layout is not supported for sets")
    stride = sum(sizes)
    offsets = [sum(sizes[: names.index(a)]) for a in "xyz"]
    fmt = [kinds[names.index(a)] for a in "xyz"]
    points = [
        tuple(struct.unpack_from("<" + fmt[i], body, skip + n * stride + offsets[i])[0] for i in range(3))
        for n in range(count)
    ]
    return _box(points, faces)  # type: ignore[arg-type]


def _is_binary_stl(body: bytes) -> bool:
    return len(body) >= 84 and len(body) == 84 + 50 * struct.unpack("<I", body[80:84])[0]


def read_box(body: bytes, ext: str) -> MeshBox:
    """Bounding box of a stored model; raises UrlRefused (user-fit message) for glTF, empty, malformed or over-12M-triangle meshes."""
    try:
        return _read_box(body, ext)
    except UrlRefused:
        raise  # already a clear message (oversize, empty, unsupported)
    except (IndexError, ValueError, struct.error, OverflowError) as e:  # a hostile or broken file from the internet
        raise UrlRefused(f"the {ext} file is malformed ({type(e).__name__})") from e


def _read_box(body: bytes, ext: str) -> MeshBox:
    if ext == "stl":
        if _is_binary_stl(body) or (len(body) >= 84 and not body.lstrip()[:5].lower() == b"solid"):
            return _binary_stl(body)
        triangles = body.count(b"endfacet")
        _refuse_oversize(triangles)
        return _box(_vertices(_VERTEX, body), triangles)
    if ext == "obj":
        return _obj(body)
    if ext == "ply":
        return _ply(body)
    raise UrlRefused(f"sets support stl, obj and ply meshes, not {ext}")
