# backend/app/assets/web/model.py
"""One catalog hit, as found by an adapter."""

from dataclasses import dataclass, field
from typing import Any

FORMAT_RANK = {"glb": 0, "gltf": 1, "stl": 2, "obj": 3, "ply": 4}


@dataclass
class Hit:
    source: str
    id: str
    title: str
    author: str
    license: str  # SPDX id
    license_url: str
    nc: bool
    formats: list[str]
    size_hint: int | None
    preview_url: str
    page_url: str
    download_url: str = field(repr=False, default="")

    @property
    def handle(self) -> str:
        return f"{self.source}:{self.id}"

    def public(self) -> dict[str, Any]:
        return {"handle": self.handle, "source": self.source, "id": self.id, "title": self.title, "author": self.author,
                "license": self.license, "license_url": self.license_url, "nc": self.nc, "formats": self.formats,
                "size_hint": self.size_hint, "preview_url": self.preview_url, "page_url": self.page_url, "download": self.handle}
