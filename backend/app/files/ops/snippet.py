# backend/app/files/ops/snippet.py
"""Accent-insensitive matching of query words inside a passage and a short snippet with the match in [..]."""

import unicodedata

CONTEXT = 70


def folded_with_map(text: str) -> tuple[str, list[int]]:
    """Lower case ASCII-folded text and, for every folded character, the index it came from in `text`."""
    chars: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        for f in unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode().lower():
            chars.append(f)
            origin.append(i)
    return "".join(chars), origin


def fold_word(word: str) -> str:
    return folded_with_map(word)[0] or word.lower()


def snippet_of(text: str, words: list[str]) -> tuple[str, int]:
    """(snippet, number of word occurrences). The first match is wrapped in [..]; whitespace is collapsed."""
    folded, origin = folded_with_map(text)
    count, first = 0, None
    for w in words:
        needle = fold_word(w)
        start = folded.find(needle) if needle else -1
        while start >= 0:
            count += 1
            if first is None or start < first[0]:
                first = (start, start + len(needle))
            start = folded.find(needle, start + len(needle))
    if first is None:
        return " ".join(text.split())[: 2 * CONTEXT], 0
    a = origin[first[0]]
    b = origin[first[1] - 1] + 1
    while b < len(text) and text[b].isalnum():
        b += 1  # the match is a word prefix: show the whole word
    lead, tail = text[max(0, a - CONTEXT) : a], text[b : b + CONTEXT]
    return " ".join(f"{lead}[{text[a:b]}]{tail}".split()), count
