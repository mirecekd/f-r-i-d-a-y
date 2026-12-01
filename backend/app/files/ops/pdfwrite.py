# backend/app/files/ops/pdfwrite.py
"""A tiny text-only PDF writer: A4, Helvetica core font, word wrapping, pagination, Latin-2 transliterated to ASCII."""

import textwrap
import unicodedata

PAGE_W, PAGE_H, MARGIN = 595, 842, 56
SIZES = {"h1": 18, "h2": 15, "h3": 13, "p": 11}
MAX_PAGES = 400
_EXTRA = {
    "ł": "l",
    "Ł": "L",
    "đ": "d",
    "Đ": "D",
    "ß": "ss",
    "–": "-",
    "—": "-",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "„": '"',
    "…": "...",
    "•": "*",
    "\t": "    ",
}


def ascii_text(text: str) -> str:
    """Transliterate to printable ASCII: 'Příliš žluťoučký' -> 'Prilis zlutoucky'."""
    out = []
    for ch in text:
        if ch in _EXTRA:
            out.append(_EXTRA[ch])
            continue
        plain = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
        out.append(plain if plain else "?" if ord(ch) > 127 else ch)
    return "".join(c for c in "".join(out) if c == "\n" or 32 <= ord(c) < 127)


def _escape(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _lines(markdown: str) -> list[tuple[str, str]]:
    """(style, text) lines: headings get their own style, long lines are wrapped to the page width."""
    out: list[tuple[str, str]] = []
    for raw in ascii_text(markdown).split("\n"):
        line = raw.rstrip()
        style = "p"
        for mark, name in (("### ", "h3"), ("## ", "h2"), ("# ", "h1")):
            if line.startswith(mark):
                style, line = name, line[len(mark) :]
                break
        line = line.replace("**", "")
        width = int((PAGE_W - 2 * MARGIN) / (SIZES[style] * 0.5))
        out.extend((style, part) for part in (textwrap.wrap(line, width, subsequent_indent="  ") or [""]))
    return out


def _pages(lines: list[tuple[str, str]]) -> list[bytes]:
    pages: list[list[str]] = [[]]
    y = PAGE_H - MARGIN
    for style, text in lines:
        size = SIZES[style]
        lead = size * 1.4 + (6 if style != "p" else 0)
        if y - lead < MARGIN:
            if len(pages) >= MAX_PAGES:
                break
            pages.append([])
            y = PAGE_H - MARGIN
        y -= lead
        font = "/F2" if style != "p" else "/F1"
        pages[-1].append(f"BT {font} {size} Tf {MARGIN} {y:.1f} Td ({_escape(text)}) Tj ET")
    return ["\n".join(p).encode("ascii") for p in pages]


def markdown_pdf(markdown: str, title: str = "") -> bytes:
    """Render Markdown-ish text (headings, plain lines) as a PDF; returns the file bytes."""
    contents = _pages(_lines(markdown))
    n = len(contents)
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(n))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for i, body in enumerate(contents):
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] /Contents {6 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode()
        )
        objs.append(f"<< /Length {len(body)} >>\nstream\n".encode() + body + b"\nendstream")
    info = f"<< /Title ({_escape(ascii_text(title)[:120])}) /Producer (Friday) >>".encode()
    objs.append(info)
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for num, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {len(objs)} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)
