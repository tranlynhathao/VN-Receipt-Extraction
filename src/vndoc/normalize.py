"""Turn receipt text into comparable field values.

The same functions normalise the MC-OCR annotations and every system's predictions, so that a
difference in score is a difference in what was read, not in formatting.
"""

from __future__ import annotations

import re
import unicodedata

FIELDS = ("seller", "address", "date", "time", "total")

# Printed captions that the MC-OCR annotators included in the field boxes.
_ADDRESS_KEYS = r"(?:địa\s*chỉ|đ\s*/\s*c|đc|dc|đ\.c|add(?:ress)?)\s*[:.]?"
_SELLER_KEYS = (
    r"(?:(?:t[iì]?[êeề]n\s*đ[ạa]i\s*l[ýy]|merchant(?:\s*name)?)\s*[:.]?"
    r"|(?:c[ửu]a\s*h[àa]ng|đơn\s*vị\s*bán(?:\s*hàng)?)\s*:)"
)


def clean_text(s: str | None) -> str:
    """Unicode NFC, single spaces, no space before punctuation."""
    if not s:
        return ""
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,.:;])", r"\1", s)
    return s


def fold(s: str | None) -> str:
    """Comparison key: lower case, no diacritics, punctuation as spaces."""
    s = clean_text(s).lower().replace("đ", "d")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^\w]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def seller(s: str | None) -> str:
    s = clean_text(s)
    s = re.sub(rf"^{_SELLER_KEYS}\s*", "", s, flags=re.I).strip(" -:,")
    # the logo and the printed name are often both annotated: "KAI TEA KAI TEA" is "KAI TEA"
    words = s.split()
    half = len(words) // 2
    if half and len(words) % 2 == 0 and fold(" ".join(words[:half])) == fold(" ".join(words[half:])):
        s = " ".join(words[half:])
    return s


def address(s: str | None) -> str:
    s = clean_text(s)
    s = re.sub(rf"^{_ADDRESS_KEYS}\s*", "", s, flags=re.I)
    return s.strip(" -:,")


_DATE = re.compile(r"(?<![\d/.:])(\d{1,2}) ?([/.\-]) ?(\d{1,2}) ?\2 ?(\d{4}|\d{2})(?!\d)")
_DATE_WORDS = re.compile(r"ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", re.I)
_DATE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_TIME = re.compile(r"(?<![\d/.])([01]?\d|2[0-3])\s*[:hH.]\s*([0-5]\d)(?:\s*[:.]\s*[0-5]\d)?(?![\d/\-])")
_TIME_SPACED = re.compile(r"(?<![\d/.\-])([01]?\d|2[0-3]) ([0-5]\d)(?: [0-5]\d)?(?![\d/.\-])")


def date(s: str | None) -> str | None:
    """First date in the text as YYYY-MM-DD (day first, as Vietnamese receipts print it)."""
    s = clean_text(s)
    candidates = [(int(m.group(3)), int(m.group(2)), int(m.group(1))) for m in _DATE_ISO.finditer(s)]
    candidates += [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for m in _DATE_WORDS.finditer(s)]
    for m in _DATE.finditer(s):
        y = int(m.group(4)) + 2000 if len(m.group(4)) == 2 else int(m.group(4))
        candidates.append((int(m.group(1)), int(m.group(3)), y))
    valid = [(d, mo, y) for d, mo, y in candidates if 1 <= d <= 31 and 1 <= mo <= 12 and 1990 <= y <= 2100]
    if not valid:
        return None
    d, mo, y = valid[0]
    return f"{y:04d}-{mo:02d}-{d:02d}"


def time(s: str | None) -> str | None:
    """First time of day in the text as HH:MM; dates are removed first so 12.08 is not a time."""
    s = clean_text(s)
    s = _DATE_ISO.sub(" ", _DATE.sub(" ", s))
    m = _TIME.search(s) or _TIME_SPACED.search(s)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if re.search(r"\b(CH|PM)\b", s, re.I) and h < 12:
        h += 12
    return f"{h:02d}:{mi:02d}"


_GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,] ?\d{3})+(?:[.,]\d{1,2}(?!\d))?")
_AMOUNT = re.compile(r"\d{1,3}(?P<sep>[.,] ?| )\d{3}(?:(?P=sep)\d{3})*(?:[.,]\d{1,2}(?!\d))?|\d+(?:[.,]\d{1,2}(?!\d))?")


def amount(s: str | int | float | None) -> int | None:
    """The last money amount in the text, in đồng.

    "74,000" and "74.000" are both seventy-four thousand; a two-digit tail after the last
    separator ("36,490.00") is a decimal part and is dropped. Amounts grouped with "." or ","
    win over bare digits.
    """
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return int(round(s))
    s = clean_text(s)
    # Grouping with "." or "," is the strongest sign of money; a bare run of digits may be a
    # counter number or a phone number, so it is used only when nothing else is there.
    found = [m.group(0).strip() for m in _GROUPED.finditer(s)] or [m.group(0).strip() for m in _AMOUNT.finditer(s)]
    if not found:
        return None
    tok = found[-1]
    if m := re.fullmatch(r"(.*\d{3}|\d+)[.,]\d{1,2}", tok):
        tok = m.group(1)  # drop a decimal part: 16,200.00 or 35000.00
    digits = re.sub(r"\D", "", tok)
    return int(digits) if digits else None
