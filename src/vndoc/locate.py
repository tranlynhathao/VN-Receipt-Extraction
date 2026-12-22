"""Find where each value the vision LLM read is printed, using the text lines a CPU OCR model found.

The LLM gives the value but not a reliable position; a text-line OCR gives exact positions but reads
Vietnamese poorly (it drops diacritics). Matching the two on folded text, or on digits for dates,
times and amounts, gives a box around the printed value. A field with no matching line gets no box.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from vndoc.normalize import fold

TEXT_MATCH = 80  # partial_ratio on folded text for a line to count as part of a text value
# captions of the amount due, folded; a subtotal can print the same number on an earlier line
DUE = ("thanh toan", "t toan", "phai tra", "tong cong", "can tra", "total")


@dataclass
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_quad(cls, quad, text: str) -> Line:
        xs, ys = [p[0] for p in quad], [p[1] for p in quad]
        return cls(text, float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def h(self) -> float:
        return max(self.y1 - self.y0, 1.0)


def digits(s: str) -> str:
    return "".join(c for c in s if c.isdigit())


def span(line: Line, start: int, end: int) -> list[float]:
    """The part of a line holding characters start..end, assuming even character widths."""
    n = max(len(line.text), 1)
    w = line.x1 - line.x0
    pad = line.h * 0.15
    return [line.x0 + w * start / n - pad, line.y0, line.x0 + w * end / n + pad, line.y1]


def digit_span(text: str, want: str) -> tuple[int, int] | None:
    """Character range of `want`'s digits in `text`, allowing any separators between them."""
    pattern = r"(?<!\d)" + r"\D{0,2}".join(map(re.escape, want)) + r"(?!\d)"
    m = re.search(pattern, text)
    return (m.start(), m.end()) if m else None


def is_due(lines: list[Line], amount: Line) -> bool:
    """Whether the amount's own line, or a line beside it on the same row, is captioned as the amount due."""
    row = [o for o in lines if abs(o.cy - amount.cy) <= amount.h * 0.6 and o.x0 <= amount.x1]
    return any(k in fold(o.text) for o in row for k in DUE)


def locate_number(lines: list[Line], value: str, prefer: str) -> list[list[float]]:
    """A date, time or amount: the line whose digits hold the value's digits, cut to that part.

    `prefer` breaks ties between several such lines: "exact" for an amount (a line that is just the
    number, one captioned as the amount due before others, then the topmost, since the amount due is
    printed before the cash and change lines), "first" otherwise.
    """
    want = digits(value)
    if len(want) < 2:
        return []
    hits = []
    for line in lines:
        where = digit_span(line.text, want)
        if where:
            extra = len(digits(line.text)) - len(want)
            key = (extra, not is_due(lines, line), line.y0) if prefer == "exact" else (line.y0, extra)
            hits.append((key, line, where))
    if not hits:
        return []
    _, line, (a, b) = min(hits, key=lambda h: h[0])
    if a == 0 and b >= len(line.text.rstrip()):
        return [[line.x0, line.y0, line.x1, line.y1]]
    return [span(line, a, b)]


def locate_text(lines: list[Line], value: str) -> list[list[float]]:
    """A name or address: the best matching line and the matching lines printed just around it."""
    v = fold(value)
    if not v:
        return []
    scored = [(fuzz.partial_ratio(fold(line.text), v), line) for line in lines if len(fold(line.text)) >= 3]
    good = [(s, line) for s, line in scored if s >= TEXT_MATCH]
    if not good:
        return []
    best = max(good, key=lambda t: (t[0], len(t[1].text)))[1]
    near = [line for _, line in good if abs(line.cy - best.cy) <= 4 * best.h]
    return [[line.x0, line.y0, line.x1, line.y1] for line in sorted(near, key=lambda line: line.y0)]


def locate(lines: list[Line], field: str, value: str | None) -> list[list[float]]:
    if not value:
        return []
    if field == "total":
        return locate_number(lines, value, "exact")
    if field in ("date", "time"):
        return locate_number(lines, value, "first")
    return locate_text(lines, value)
