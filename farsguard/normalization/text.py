"""The deterministic Persian text normalization engine.

Two representations of every text are maintained at all times:

1. **Original text** — never modified, returned to the caller.
2. **Normalized text** — a deterministic, matching-friendly form. Every
   character of the normalized text remembers the index of the original
   character it came from (:attr:`NormalizedText.offsets`), so any span
   detected in normalized space can be highlighted in the original input.

The matching normalization removes ZWNJ and zero-width characters, folds
Arabic letters to their Persian equivalents, folds Persian/Arabic digits to
ASCII, removes diacritics and tatweel, collapses letter elongations and
whitespace runs, and lower-cases ASCII letters. The display normalization is
identical except that ZWNJ is preserved (correct Persian rendering: «می‌روم»).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Tuple

from ..config import LibraryConfig, DEFAULT_CONFIG
from .unicode import (
    ARABIC_DIACRITICS,
    ARABIC_TO_PERSIAN,
    DIGIT_MAP,
    PUNCTUATION_MAP,
    SPACE_LIKE,
    TATWEEL,
    ZWNJ,
    ZERO_WIDTH_CHARS,
    is_letter_char,
    is_word_char,
)


@dataclass(frozen=True)
class NormalizedText:
    """Result of normalization: the original, the normalized text and the
    normalized-index -> original-index mapping."""

    original: str
    text: str
    offsets: Tuple[int, ...]

    def __post_init__(self) -> None:
        if len(self.text) != len(self.offsets):
            raise ValueError("offsets must have one entry per normalized char")

    def span_to_original(self, start: int, end: int) -> Tuple[int, int]:
        """Map a [start, end) span in normalized space to original space.

        The returned span is inclusive-exclusive in original indices and
        includes every original character (diacritics, ZWNJ, dropped repeated
        letters) that sits between the mapped endpoints, so highlights never
        cut a word in half.
        """
        n = len(self.offsets)
        if n == 0:
            return (0, 0)
        start = max(0, min(start, n - 1))
        end = max(start + 1, min(end, n))
        o_start = self.offsets[start]
        o_end = self.offsets[end - 1] + 1
        # Extend the end so that dropped original characters that were
        # skipped *between* the mapped endpoints are included (they already
        # are, by construction). If the match ends at a dropped elongation
        # the caller may extend; we do not guess here.
        return (o_start, min(o_end, len(self.original)))

    def original_slice(self, start: int, end: int) -> str:
        o_start, o_end = self.span_to_original(start, end)
        return self.original[o_start:o_end]

    def tokens(self) -> List[Tuple[int, int, str]]:
        """Word-character runs of the normalized text as (start, end, word)."""
        out: List[Tuple[int, int, str]] = []
        i, n = 0, len(self.text)
        while i < n:
            if is_word_char(self.text[i]):
                j = i + 1
                while j < n and is_word_char(self.text[j]):
                    j += 1
                out.append((i, j, self.text[i:j]))
                i = j
            else:
                i += 1
        return out


class TextNormalizer:
    """Deterministic, offline Persian/Arabic-script normalizer."""

    _TRIPLE_RUN = re.compile(r"(.)\1\1")

    def __init__(self, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self.config = config

    # -- public API ---------------------------------------------------------

    def normalize(self, text: str, *, keep_zwnj: bool = True) -> NormalizedText:
        """Normalize ``text`` and keep the original->normalized offset map.

        ``keep_zwnj=True`` (display form) preserves ZWNJ; ``keep_zwnj=False``
        (matching form) removes it together with every other zero-width or
        bidi-controlling character.
        """
        if not isinstance(text, str):
            raise TypeError(
                f"Expected str, got {type(text).__name__}; "
                "decode bytes explicitly (e.g. text.decode('utf-8')) first"
            )
        display, matching = self.normalize_pair(text)
        return display if keep_zwnj else matching

    def normalize_pair(self, text: str) -> Tuple[NormalizedText, NormalizedText]:
        """Normalize once into both representations (display + matching).

        A single NFKC pass and a single character loop fill both output
        buffers; used by the analyzer where both forms are needed.
        """
        if not isinstance(text, str):
            raise TypeError(
                f"Expected str, got {type(text).__name__}; "
                "decode bytes explicitly (e.g. text.decode('utf-8')) first"
            )
        src = unicodedata.normalize("NFKC", text)
        disp_chars: List[str] = []
        disp_offs: List[int] = []
        match_chars: List[str] = []
        match_offs: List[int] = []
        for idx, ch in enumerate(src):
            mapped = self._map_char(ch, keep_zwnj=True)
            if mapped is not None:
                if "A" <= mapped <= "Z":
                    mapped = mapped.lower()
                disp_chars.append(mapped)
                disp_offs.append(idx)
            mapped = self._map_char(ch, keep_zwnj=False)
            if mapped is not None:
                if "A" <= mapped <= "Z":
                    mapped = mapped.lower()
                match_chars.append(mapped)
                match_offs.append(idx)
        d_text, d_offs = self._collapse(disp_chars, disp_offs)
        m_text, m_offs = self._collapse(match_chars, match_offs)
        return (
            NormalizedText(original=text, text=d_text, offsets=tuple(d_offs)),
            NormalizedText(original=text, text=m_text, offsets=tuple(m_offs)),
        )

    # -- internals ----------------------------------------------------------

    def _map_char(self, ch: str, *, keep_zwnj: bool) -> "str | None":
        if self.config.remove_diacritics and (ch in ARABIC_DIACRITICS or ch == TATWEEL):
            return None
        if ch == ZWNJ:
            return ch if keep_zwnj else None
        if ch in ZERO_WIDTH_CHARS:
            return None
        if ch in ARABIC_TO_PERSIAN:
            return ARABIC_TO_PERSIAN[ch]
        if ch in DIGIT_MAP:
            return DIGIT_MAP[ch]
        if ch in PUNCTUATION_MAP:
            return PUNCTUATION_MAP[ch]
        if ch in SPACE_LIKE:
            return " "
        if ch.isspace():
            return " "
        return ch

    def _collapse(
        self, chars: List[str], offs: List[int]
    ) -> Tuple[str, List[int]]:
        """Collapse whitespace runs (-> 1 space) and letter elongations.

        A maximal run of >= 3 identical letters collapses to a single letter
        (deliberate elongation like "حشششری" -> "حشری"); runs of exactly 2 are
        preserved because legitimate Persian words contain doubled letters
        ("الله", "شش", English "hello").

        Fast path: when the buffer has no double spaces, no boundary spaces
        and no triple letter runs (checked with C-level string operations),
        the Python loops are skipped entirely.
        """
        if not chars:
            return "", []
        joined = "".join(chars)
        needs_ws = "  " in joined or joined[0] == " " or joined[-1] == " "
        needs_rep = (
            self.config.collapse_repeats and self._TRIPLE_RUN.search(joined)
        ) is not None
        if not needs_ws and not needs_rep:
            return joined, offs

        # whitespace runs -> single space
        tmp: List[str] = []
        tmp_offs: List[int] = []
        for ch, oi in zip(chars, offs):
            if ch == " " and tmp and tmp[-1] == " ":
                continue
            tmp.append(ch)
            tmp_offs.append(oi)
        # letter elongation runs >= 3 -> 1
        out: List[str] = []
        out_offs: List[int] = []
        i, n = 0, len(tmp)
        while i < n:
            ch = tmp[i]
            if self.config.collapse_repeats and is_letter_char(ch):
                j = i
                while j < n and tmp[j] == ch:
                    j += 1
                run = j - i
                if run >= 3:
                    out.append(ch)
                    out_offs.append(tmp_offs[i])
                else:
                    out.extend(tmp[i:j])
                    out_offs.extend(tmp_offs[i:j])
                i = j
            else:
                out.append(ch)
                out_offs.append(tmp_offs[i])
                i += 1
        # strip leading/trailing whitespace
        start, end = 0, len(out)
        while start < end and out[start] == " ":
            start += 1
        while end > start and out[end - 1] == " ":
            end -= 1
        return "".join(out[start:end]), out_offs[start:end]
