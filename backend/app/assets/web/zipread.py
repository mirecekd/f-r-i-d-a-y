# backend/app/assets/web/zipread.py
"""Read the one model file inside a zip archive, in memory: no extraction, entry names are never used as paths."""

import io
import zipfile

from app.assets.web.store import EXTENSIONS
from app.webpages.urlguard import UrlRefused

MAX_ENTRIES = 500
MAX_RATIO = 200  # uncompressed / compressed, above this an entry is treated as a zip bomb


def _ext(name: str) -> str:
    return name.rpartition(".")[2].lower() if "." in name.rsplit("/", 1)[-1] else ""


def single_model(body: bytes, max_bytes: int) -> tuple[bytes, str]:
    """(content, extension) of the only supported model file in the archive. Raises UrlRefused otherwise."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile as e:
        raise UrlRefused("the archive is damaged") from e
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise UrlRefused("the archive has too many files")
        models = [i for i in infos if not i.is_dir() and _ext(i.filename) in EXTENSIONS and "__MACOSX" not in i.filename]
        if len(models) != 1:
            raise UrlRefused(f"the archive must hold exactly one model file, it holds {len(models)}")
        info = models[0]
        if info.flag_bits & 0x1:
            raise UrlRefused("the archive is encrypted")
        if info.file_size > max_bytes or (info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 1024 * 1024):
            raise UrlRefused("the model inside the archive is too large or suspiciously compressed")
        try:
            with zf.open(info) as f:
                data = f.read(max_bytes + 1)  # bounded read: the declared size is not trusted
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError) as e:
            raise UrlRefused("the archive cannot be read") from e
    if len(data) > max_bytes:
        raise UrlRefused("the model inside the archive is too large")
    return data, _ext(info.filename)
