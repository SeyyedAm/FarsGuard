"""Unicode-level tables and predicates used by the normalization engine.

All mappings here are pure data (character sets/dicts); the pipeline that uses
them lives in :mod:`farsguard.normalization.text`.
"""

from __future__ import annotations

import unicodedata

# ---------------------------------------------------------------------------
# Character classes
# ---------------------------------------------------------------------------

#: Arabic diacritics (harakat), Quranic marks and the superscript alef.
ARABIC_DIACRITICS: frozenset = frozenset(
    [chr(cp) for cp in range(0x064B, 0x0660)]
    + [chr(cp) for cp in range(0x06D6, 0x06DC + 1)]
    + [chr(cp) for cp in range(0x06DF, 0x06E8 + 1)]
    + [chr(cp) for cp in range(0x06EA, 0x06ED + 1)]
    + [chr(cp) for cp in range(0x08F0, 0x08F3 + 1)]
    + ["\u0670"]
)

#: Tatweel / kashida elongation character.
TATWEEL = "\u0640"

#: ZWNJ is handled separately (it may be kept in the display form), everything
#: else zero-width or bidi-controlling is always removed: they can be used to
#: hide offensive words from naive scanners.
ZWNJ = "\u200C"
ZWJ = "\u200D"
ZERO_WIDTH_CHARS: frozenset = frozenset(
    ["\u200B", ZWJ, "\u200E", "\u200F", "\uFEFF", "\u00AD"]
    + [chr(cp) for cp in range(0x202A, 0x202E + 1)]
    + [chr(cp) for cp in range(0x2066, 0x2069 + 1)]
)

#: Whitespace-like characters that should behave as a plain space.
#: (Zero-width characters 0x200B-0x200D are handled as zero-width, not space.)
SPACE_LIKE: frozenset = frozenset(
    ["\u00A0", "\u3000", "\t", "\r", "\n", "\v", "\f"]
    + [chr(cp) for cp in range(0x2000, 0x200A + 1)]
)

# ---------------------------------------------------------------------------
# Character mappings
# ---------------------------------------------------------------------------

#: Arabic letters that are visually confusable with (or orthographic variants
#: of) their Persian equivalents.
ARABIC_TO_PERSIAN: dict = {
    "\u064A": "\u06CC",  # Arabic yeh -> Persian yeh
    "\u0649": "\u06CC",  # alef maksura -> yeh
    "\u06D2": "\u06CC",  # Urdu yeh barree -> yeh
    "\u0643": "\u06A9",  # Arabic kaf -> Persian kaf (keheh)
    "\u0623": "\u0627",  # alef with hamza above -> alef
    "\u0625": "\u0627",  # alef with hamza below -> alef
    "\u0671": "\u0627",  # alef wasla -> alef
    "\u0624": "\u0648",  # waw with hamza -> waw
    "\u0626": "\u06CC",  # yeh with hamza -> yeh
    "\u0629": "\u0647",  # teh marbuta -> heh
    "\u06C0": "\u0647",  # heh with yeh above -> heh
}

#: Persian (0x06F0..) and Arabic-Indic (0x0660..) digits -> ASCII digits.
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
DIGIT_MAP: dict = {}
for _i, _c in enumerate(PERSIAN_DIGITS):
    DIGIT_MAP[_c] = str(_i)
for _i, _c in enumerate(ARABIC_DIGITS):
    DIGIT_MAP[_c] = str(_i)

#: Arabic-script punctuation -> ASCII equivalents. Guillemets «» are kept as
#: they are needed for quote/context detection.
PUNCTUATION_MAP: dict = {
    "؟": "?",   # Arabic question mark
    "،": ",",   # Arabic comma
    "؛": ";",   # Arabic semicolon
    "۔": ".",   # Urdu full stop
    "٫": ".",   # Arabic decimal separator
    "٬": ",",   # Arabic thousands separator
    "٪": "%",   # Arabic percent sign
}


# ---------------------------------------------------------------------------
# Predicates
# ---------------------------------------------------------------------------

def is_arabic_diacritic(ch: str) -> bool:
    return ch in ARABIC_DIACRITICS


def is_zero_width(ch: str) -> bool:
    return ch in ZERO_WIDTH_CHARS or ch == ZWJ


def is_persian_letter(ch: str) -> bool:
    """True for Arabic-script letters in the ranges used by Persian."""
    cp = ord(ch)
    if 0x0620 <= cp <= 0x064A or 0x066E <= cp <= 0x06D3 or 0x06FA <= cp <= 0x06FF:
        return ch not in ARABIC_DIACRITICS and ch != TATWEEL
    if 0x0750 <= cp <= 0x077F or 0x08A0 <= cp <= 0x08FF or 0xFB50 <= cp <= 0xFDFF or 0xFE70 <= cp <= 0xFEFF:
        return True  # presentation forms are folded by NFKC, but stay safe
    return False


def is_ascii_letter(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def is_digit_char(ch: str) -> bool:
    return "0" <= ch <= "9"


def is_word_char(ch: str) -> bool:
    """True for characters that can be part of a word in normalized text.

    Persian/Arabic letters, ASCII letters, digits and underscore. Diacritics,
    ZWNJ, tatweel and punctuation are *not* word characters (this is what
    makes word-boundary checks work).
    """
    if is_persian_letter(ch) or is_ascii_letter(ch) or is_digit_char(ch):
        return True
    return ch == "_"


def is_letter_char(ch: str) -> bool:
    """Word character excluding digits/underscore (used for repeat collapsing)."""
    return is_persian_letter(ch) or is_ascii_letter(ch)


def unicode_normalize(text: str, form: str = "NFKC") -> str:
    """Apply a Unicode normalization form (NFC/NFD/NFKC/NFKD)."""
    if form not in ("NFC", "NFD", "NFKC", "NFKD"):
        raise ValueError(f"Unsupported Unicode normalization form: {form!r}")
    return unicodedata.normalize(form, text)
