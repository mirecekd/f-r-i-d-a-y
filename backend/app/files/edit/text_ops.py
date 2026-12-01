# backend/app/files/edit/text_ops.py
"""Edit operations for plain text, Markdown and CSV (and, through `JsonEditor`, JSON) kept as one decoded string."""

import difflib
import json
import re
from typing import Any

from app.files.textdecode import decode_text

MAX_TEXT_ARG = 100_000
MAX_JSON_CHARS = 2_000_000
MAX_PATH_SEGMENTS = 20
DIFF_CHARS = 3000
_FENCE = re.compile(r"^\s*(```|~~~)")


class EditError(ValueError):
    """The edit as a whole cannot be saved; the message is safe to show to the model."""


def text_arg(op: dict[str, Any], key: str, required: bool = True) -> str:
    """The string argument `key` of an op; `ValueError` (the skip reason) when it is missing or too long."""
    value = op.get(key)
    if not isinstance(value, str) or (required and not value):
        raise ValueError(f"{key} must be a {'non-empty ' if required else ''}string")
    if len(value) > MAX_TEXT_ARG:
        raise ValueError(f"{key} is longer than {MAX_TEXT_ARG} characters")
    return value


class TextEditor:
    kinds = ("text", "markdown", "csv")

    def __init__(self, raw: bytes, kind: str, allow_formulas: bool = False):
        self.kind = kind
        self.original, self.encoding = decode_text(raw)
        self.text = self.original

    def op_replace_text(self, op: dict[str, Any]) -> None:
        find, replace = text_arg(op, "find"), text_arg(op, "replace", required=False)
        if find not in self.text:
            raise ValueError(f"text not found: {find[:40]!r}")
        self.text = self.text.replace(find, replace, -1 if op.get("all") else 1)

    def op_append(self, op: dict[str, Any]) -> None:
        add = text_arg(op, "text")
        head = self.text if not self.text or self.text.endswith("\n") else self.text + "\n"
        self.text = head + add + ("" if add.endswith("\n") else "\n")

    def op_insert_after(self, op: dict[str, Any]) -> None:
        if self.kind != "markdown":
            raise ValueError("insert_after works on Markdown files only")
        wanted = text_arg(op, "heading").lstrip("#").strip().lower()
        add = text_arg(op, "text")
        lines, fenced = self.text.split("\n"), False
        for i, line in enumerate(lines):
            fenced ^= bool(_FENCE.match(line))
            match = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
            if fenced or not match or match.group(1).strip().lower() != wanted:
                continue
            tail = lines[i + 1 :]
            gap = [""] if tail and tail[0].strip() else []
            self.text = "\n".join([*lines[: i + 1], "", *add.rstrip("\n").split("\n"), *gap, *tail])
            return
        raise ValueError(f"heading not found: {wanted[:40]!r}")

    def finish(self) -> bytes:
        try:
            return self.text.encode(self.encoding)
        except UnicodeEncodeError:
            return self.text.encode("utf-8")

    def diff(self) -> str | None:
        lines = difflib.unified_diff(
            self.original.splitlines(), self.text.splitlines(), "before", "after", lineterm="", n=1
        )
        return "\n".join(lines)[:DIFF_CHARS]


class JsonEditor(TextEditor):
    kinds = ("json",)

    def __init__(self, raw: bytes, kind: str, allow_formulas: bool = False):
        super().__init__(raw, kind)
        try:
            json.loads(self.original)
            self.valid_before = True
        except ValueError:
            self.valid_before = False

    def op_set_path(self, op: dict[str, Any]) -> None:
        path = text_arg(op, "path")
        if "value" not in op:
            raise ValueError("value is missing")
        keys = path.split(".")
        if len(keys) > MAX_PATH_SEGMENTS or not all(keys):
            raise ValueError(f"path must be 1-{MAX_PATH_SEGMENTS} non-empty dotted segments")
        try:
            data = json.loads(self.text)
        except ValueError:
            raise ValueError("the file is not valid JSON") from None
        node = data
        for key in keys[:-1]:
            node = self._step(node, key, create=True)
        last = keys[-1]
        if isinstance(node, dict):
            node[last] = op["value"]
        elif isinstance(node, list) and last.isdigit() and int(last) <= len(node):
            if int(last) < len(node):
                node[int(last)] = op["value"]
            else:
                node.append(op["value"])
        else:
            raise ValueError(f"cannot set '{last}' there")
        out = json.dumps(data, ensure_ascii=False, indent=2 if "\n" in self.text.strip() else None)
        if len(out) > MAX_JSON_CHARS:
            raise ValueError(f"result would be larger than {MAX_JSON_CHARS} characters")
        self.text = out

    @staticmethod
    def _step(node: Any, key: str, create: bool) -> Any:
        if isinstance(node, dict):
            if key not in node and create:
                node[key] = {}
            if key in node:
                return node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            return node[int(key)]
        raise ValueError(f"path segment '{key}' does not exist")

    def finish(self) -> bytes:
        if self.valid_before:
            try:
                json.loads(self.text)
            except ValueError:
                raise EditError("the edits would leave invalid JSON; nothing was saved") from None
        return super().finish()
