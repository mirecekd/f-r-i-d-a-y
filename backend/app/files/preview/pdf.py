# backend/app/files/preview/pdf.py
"""First page of the stored PDF text (the extractor writes '[page N]' markers; nothing is extracted again)."""

import re

_PAGE = re.compile(r"^\[page (\d+)\]\n?", re.MULTILINE)


def first_page(text: str) -> str:
    """Text of the first page that has any words; the whole text when there are no page markers."""
    marks = list(_PAGE.finditer(text))
    if not marks:
        return text
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[mark.end():end].strip()
        if body:
            return body
    return ""
