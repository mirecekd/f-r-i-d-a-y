# backend/app/files/ops/convert.py
"""convert_file conversions that need no new dependency: (source kind, target) -> bytes."""

import csv
import io
import json
import zipfile
from collections.abc import Callable
from typing import Any

from app.files import store
from app.files.common import ExtractError
from app.files.ops import convert_image, export
from app.files.ops.stored import OpsError, clean_name, unique_names
from app.files.textdecode import decode_text
from app.files.ziputil import open_zip

MAX_ROWS = export.MAX_ROWS
Converter = Callable[[bytes, dict[str, Any], dict[str, Any]], tuple[bytes, str]]
ALIASES = {"jpeg": "jpg", "markdown": "md", "text": "txt", "word": "docx", "excel": "xlsx", "spreadsheet": "xlsx"}
FRIENDLY = {"markdown": "md", "text": "txt", "code": "txt"}


def _text(meta: dict[str, Any]) -> str:
    return store.text_of(meta["id"])


def _plain(markdown: str) -> str:
    return "\n".join(ln.lstrip("#").strip() if ln.startswith("#") else ln for ln in markdown.split("\n"))


def xlsx_rows(raw: bytes) -> list[tuple[str, list[list[Any]]]]:
    from openpyxl import load_workbook

    open_zip(raw)
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as e:  # openpyxl raises many types for damaged workbooks
        raise OpsError(f"the workbook cannot be read ({type(e).__name__})") from e
    try:
        sheets = []
        for ws in wb.worksheets:
            rows = [list(r) for _, r in zip(range(MAX_ROWS), ws.iter_rows(values_only=True), strict=False)]
            while rows and not any(c not in (None, "") for c in rows[-1]):
                rows.pop()
            sheets.append((ws.title, rows))
        return sheets
    finally:
        wb.close()


def xlsx_to_csv(raw: bytes, meta: dict[str, Any], opts: dict[str, Any]) -> tuple[bytes, str]:
    sheets = xlsx_rows(raw)
    if not opts.get("all_sheets") or len(sheets) == 1:
        return export.to_csv(sheets[0][1] if sheets else []), "csv"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, (_title, rows) in zip(unique_names([f"{t}.csv" for t, _ in sheets]), sheets, strict=True):
            z.writestr(name, export.to_csv(rows))
    return out.getvalue(), "zip"


def csv_to_xlsx(raw: bytes, meta: dict[str, Any], opts: dict[str, Any]) -> tuple[bytes, str]:
    text, _ = decode_text(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    csv.field_size_limit(1_000_000)
    try:
        rows = [r for _, r in zip(range(MAX_ROWS), csv.reader(io.StringIO(text, newline=""), dialect), strict=False)]
    except csv.Error as e:
        raise OpsError(f"the CSV cannot be parsed ({e})") from e
    return export.to_xlsx(rows, meta["name"].rsplit(".", 1)[0]), "xlsx"


def json_to_csv(raw: bytes, meta: dict[str, Any], opts: dict[str, Any]) -> tuple[bytes, str]:
    try:
        data = json.loads(decode_text(raw)[0])
    except ValueError as e:
        raise OpsError("the file is not valid JSON") from e
    if not isinstance(data, list) or not data or not all(isinstance(o, dict) for o in data):
        raise OpsError("json to csv needs a non-empty list of flat objects")
    keys: list[str] = []
    for obj in data[:MAX_ROWS]:
        keys.extend(k for k in obj if k not in keys)
    flat = lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v  # noqa: E731
    return export.to_csv([keys, *[[flat(o.get(k)) for k in keys] for o in data[:MAX_ROWS]]]), "csv"


def _text_converter(fmt: str) -> Converter:
    def run(raw: bytes, meta: dict[str, Any], opts: dict[str, Any]) -> tuple[bytes, str]:
        text = _text(meta)
        if fmt == "docx":
            return export.to_docx(text, meta["name"], plain=meta["kind"] != "markdown"), "docx"
        return (text if fmt == "md" else _plain(text)).encode("utf-8"), fmt

    return run


def _image_converter(to: str) -> Converter:
    return lambda raw, meta, opts: (convert_image.convert(raw, to), to)


CONVERTERS: dict[tuple[str, str], Converter] = {
    ("xlsx", "csv"): xlsx_to_csv,
    ("csv", "xlsx"): csv_to_xlsx,
    ("json", "csv"): json_to_csv,
    ("docx", "md"): _text_converter("md"),
    ("docx", "txt"): _text_converter("txt"),
    ("pdf", "txt"): _text_converter("txt"),
    ("pdf", "md"): _text_converter("md"),
    ("epub", "txt"): _text_converter("txt"),
    ("text", "docx"): _text_converter("docx"),
    ("markdown", "docx"): _text_converter("docx"),
    ("code", "docx"): _text_converter("docx"),
    **{("image", t): _image_converter(t) for t in ("pdf", "png", "jpg")},
}


def supported() -> str:
    pairs = sorted({f"{FRIENDLY.get(k, k)} to {t}" for k, t in CONVERTERS})
    return "; ".join(pairs)


def convert(raw: bytes, meta: dict[str, Any], to: object, opts: dict[str, Any] | None = None) -> tuple[bytes, str]:
    """(bytes, extension) of `meta`'s file converted to `to`; OpsError lists the supported pairs for an unknown one."""
    target = ALIASES.get(str(to or "").lower().lstrip("."), str(to or "").lower().lstrip("."))
    run = CONVERTERS.get((meta["kind"], target))
    if run is None:
        raise OpsError(f"cannot convert {meta['kind']} to {target or '?'}. Supported: {supported()}")
    try:
        return run(raw, meta, opts or {})
    except ExtractError as e:
        raise OpsError(str(e)) from e


def output_title(meta: dict[str, Any]) -> str:
    stem = clean_name(meta["name"], "bin").rpartition(".")[0]
    return stem.rsplit(".", 1)[0] if "." in stem else stem
