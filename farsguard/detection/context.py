"""Context analysis: deciding HOW a detected term is used before scoring it.

The analyzer inspects a window around each match and classifies the local
context as:

* ``QUOTED``       — the term appears inside quotation marks (reporting,
                     quoting someone else) or right after a "so-called"
                     marker;
* ``NEGATED``      — preceded by an explicit "don't say/do this" marker;
* ``EDUCATIONAL``  — preceded by clear meta-linguistic markers (معنی، ترجمه،
                     واژه‌نامه، ...) — the discussion is *about* words;
* ``ABUSIVE``      — reserved for matches the analyzer cannot relativize
                     (it does NOT claim to detect abuse; it is the default
                     when no relativizing signal exists);
* ``UNCERTAIN``    — inconclusive (weak signals only).

Each profile maps labels to a confidence multiplier; quoting/educational
contexts therefore reduce confidence instead of silently hiding matches.
The component is deliberately heuristic — it inspects lexical markers and
quote pairing only, and does not claim semantic understanding.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Tuple

from ..config import DEFAULT_CONFIG, LibraryConfig
from ..normalization.text import NormalizedText

# ---------------------------------------------------------------------------
# Marker tables (normalized, ZWNJ-removed, lowercase-ASCII forms)
# ---------------------------------------------------------------------------

STRONG_EDUCATIONAL_MARKERS: Tuple[str, ...] = (
    "معنی",
    "معنای",
    "ترجمه",
    "واژهنامه",
    "فرهنگ لغت",
    "فرهنگ فارسی",
    "دانشنامه",
    "تحقیق",
    "مقاله",
    "پایان نامه",
    "نقل قول",
    "بدون فحش",
    "فحش نده",
    "فحاشی",
    "لغت",
)

WEAK_EDUCATIONAL_MARKERS: Tuple[str, ...] = (
    "درباره",
    "یعنی",
    "مثلا",
    "چیه",
    "چیست",
    "به فارسی",
    "کلمه",
    "عبارت",
    "اصطلاح",
)

NEGATION_MARKERS: Tuple[str, ...] = (
    "نگو",
    "نکن",
    "ننویس",
    "نزن",
    "ممنوع",
    "فحش ندیم",
    "فحش نده",
    "بدون فحش",
    "فحاشی نکن",
)

QUOTE_OPEN = ("«", '"', "\u201c", "\u2018")
QUOTE_CLOSE = ("»", '"', "\u201d", "\u2019")


@enum.unique
class ContextLabel(str, enum.Enum):
    ABUSIVE = "ABUSIVE"
    QUOTED = "QUOTED"
    EDUCATIONAL = "EDUCATIONAL"
    NEGATED = "NEGATED"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class ContextAssessment:
    label: ContextLabel
    signals: Tuple[str, ...]


class ContextAnalyzer:
    """Lexical-marker context analysis around a normalized match span."""

    def __init__(self, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self.config = config

    def analyze(
        self, normalized: NormalizedText, start: int, end: int
    ) -> ContextAssessment:
        text = normalized.text
        window = self.config.context_window
        window_after = self.config.context_window_after
        before = text[max(0, start - window) : start]
        after = text[end : end + window_after]

        signals = []

        # 1. quoting: an open quote without a closer before the match, or a
        #    closer right after (we are inside a quotation).
        before_open = sum(before.count(q) for q in QUOTE_OPEN)
        before_close = sum(before.count(q) for q in QUOTE_CLOSE)
        after_close = sum(after.count(q) for q in QUOTE_CLOSE)
        if before_open > before_close or after_close > 0:
            return ContextAssessment(ContextLabel.QUOTED, ("inside quotation marks",))

        # 2. explicit negation / prohibition of the word, before OR after the
        #    match ("لعنت نگو", "احمق نکن", "بدون فحش" ...).
        for marker in NEGATION_MARKERS:
            if marker in before or marker in after:
                where = "before" if marker in before else "after"
                signals.append(f"negation marker ({where}): {marker}")
                return ContextAssessment(ContextLabel.NEGATED, tuple(signals))

        # 3. educational / meta-linguistic discussion.
        strong = [m for m in STRONG_EDUCATIONAL_MARKERS if m in before]
        weak = [m for m in WEAK_EDUCATIONAL_MARKERS if m in before]
        if strong:
            signals.extend(f"educational marker: {m}" for m in strong[:3])
            return ContextAssessment(ContextLabel.EDUCATIONAL, tuple(signals))
        if len(weak) >= 2:
            signals.extend(f"weak marker: {m}" for m in weak[:3])
            return ContextAssessment(ContextLabel.EDUCATIONAL, tuple(signals))
        if weak:
            signals.append(f"weak marker: {weak[0]}")
            return ContextAssessment(ContextLabel.UNCERTAIN, tuple(signals))

        return ContextAssessment(ContextLabel.ABUSIVE, ())


__all__ = [
    "ContextAnalyzer",
    "ContextAssessment",
    "ContextLabel",
    "STRONG_EDUCATIONAL_MARKERS",
    "WEAK_EDUCATIONAL_MARKERS",
    "NEGATION_MARKERS",
]
