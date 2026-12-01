# backend/app/files/ops/mdparse.py
"""Minimal Markdown reader for export: headings, bullet and numbered lists, **bold** runs, pipe tables, paragraphs."""

import re
from dataclasses import dataclass, field

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ROW = re.compile(r"^\s*\|.*\|\s*$")
_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_NUM = re.compile(r"^\s*\d+[.)]\s+(.*)$")


@dataclass
class Block:
    kind: str  # heading | bullet | number | table | para
    text: str = ""
    level: int = 0
    rows: list[list[str]] = field(default_factory=list)


def bold_runs(text: str) -> list[tuple[str, bool]]:
    """Split a line into (text, bold) runs."""
    out, pos = [], 0
    for m in _BOLD.finditer(text):
        if m.start() > pos:
            out.append((text[pos : m.start()], False))
        out.append((m.group(1), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out or [("", False)]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse(markdown: str) -> list[Block]:
    blocks: list[Block] = []
    lines = markdown.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        if not line.strip():
            continue
        head = re.match(r"^(#{1,6})\s+(.*)$", line)
        if head:
            blocks.append(Block("heading", head.group(2).strip(), len(head.group(1))))
        elif _ROW.match(line):
            rows = [_cells(line)]
            while i < len(lines) and _ROW.match(lines[i]):
                if not _SEP.match(lines[i]):
                    rows.append(_cells(lines[i]))
                i += 1
            blocks.append(Block("table", rows=rows))
        elif re.match(r"^\s*[-*+]\s+", line):
            blocks.append(Block("bullet", re.sub(r"^\s*[-*+]\s+", "", line)))
        elif _NUM.match(line):
            blocks.append(Block("number", _NUM.sub(r"\1", line)))
        else:
            blocks.append(Block("para", line.strip()))
    return blocks
