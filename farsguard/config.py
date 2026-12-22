"""Shared configuration and constants for FarsGuard.

This module deliberately has no dependencies on other FarsGuard modules so
that every other package can import from it without cycles.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, Tuple

LIBRARY_VERSION = "0.1.0"


@enum.unique
class Severity(enum.IntEnum):
    """Configured moderation severity of a lexicon term, rule or result.

    Severity describes the *configured classification* of the term (how harsh
    the wordlist author judged it), not a measured claim about the intent of
    the person who wrote the text.
    """

    NONE = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.name

    @classmethod
    def from_string(cls, value: "Severity | str") -> "Severity":
        """Parse a severity from a case-insensitive name (e.g. ``"high"``)."""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            name = value.strip().upper()
            try:
                return cls[name]
            except KeyError:
                raise ValueError(
                    f"Unknown severity {value!r}; expected one of: "
                    + ", ".join(m.name for m in cls)
                ) from None
        raise TypeError(f"Severity must be a str or Severity, got {type(value)!r}")


@enum.unique
class MatchMode(enum.Enum):
    """How a dictionary term is matched against text.

    ``EXACT``
        The term must appear as a whole word: the character before must not be
        a word character and everything after must be a common Persian/English
        clitic or suffix (e.g. ``"کسکش"`` matches ``"کس"`` + suffix ``"کش"``).
    ``STEM``
        Like ``EXACT`` at the beginning, but *any* continuation is accepted
        (used for roots whose inflections are all offensive, e.g. ``"گایید"``).
    ``SUBSTRING``
        Raw substring match anywhere, with no boundary checks (last resort;
        easy to produce false positives, so it is rarely used in the builtin
        lexicon).
    """

    EXACT = "exact"
    STEM = "stem"
    SUBSTRING = "substring"

    @classmethod
    def from_string(cls, value: "MatchMode | str") -> "MatchMode":
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            name = value.strip().upper().replace("-", "_")
            try:
                return cls[name]
            except KeyError:
                raise ValueError(
                    f"Unknown match mode {value!r}; expected one of: "
                    + ", ".join(m.name for m in cls)
                ) from None
        raise TypeError(f"MatchMode must be a str or MatchMode, got {type(value)!r}")


#: Suggested canonical categories (any non-empty string is accepted, these are
#: what the builtin lexicon uses and what the docs recommend).
SUGGESTED_CATEGORIES: Tuple[str, ...] = (
    "profanity",
    "insult",
    "sexual",
    "harassment",
    "hate_speech",
    "custom",
)

#: Detection methods reported on each match.
DETECTION_METHODS: Tuple[str, ...] = (
    "dictionary",
    "pattern",
    "fuzzy",
    "rule",
)

#: Maximum words kept in a multiword expression when indexing.
MAX_TERM_LENGTH = 100
MAX_CATEGORY_LENGTH = 40


@dataclass(frozen=True)
class LibraryConfig:
    """Immutable runtime configuration for a FarsGuard instance."""

    #: Inputs longer than this are truncated (with a warning on the result)
    #: so that pathological inputs cannot stall regex or automaton scans.
    max_text_length: int = 200_000
    #: Maximum number of matches reported for a single text.
    max_matches: int = 200
    #: Size of the analysis-result LRU cache.
    cache_size: int = 1024
    #: Whether repeated identical analyses are served from an LRU cache.
    enable_cache: bool = True
    #: Minimum length (in characters) for a term to participate in fuzzy
    #: matching. Short terms such as "گه" are excluded to avoid false
    #: positives; they are still matched exactly.
    min_term_length_for_fuzzy: int = 4
    #: Maximum number of deleted characters indexed per fuzzy term
    #: (SymSpell-style deletion neighbourhood).
    fuzzy_index_max_deletes: int = 2
    #: Maximum accepted user regex pattern length (safety valve).
    max_pattern_length: int = 300
    #: Maximum number of user patterns/rules per instance.
    max_patterns: int = 100
    #: Collapse runs of 3+ identical letters to 2 in the matching
    #: normalization (handles deliberate elongation like "سلاممممم").
    collapse_repeats: bool = True
    #: Remove Arabic diacritics (harakat) during normalization.
    remove_diacritics: bool = True
    #: How many characters *before* a match are inspected for context
    #: markers (quotes, "معنی", negations, ...).
    context_window: int = 40
    #: Extra characters after a match that may still be inspected for a
    #: closing quote.
    context_window_after: int = 20

    def __post_init__(self) -> None:
        errors = []
        if self.max_text_length < 1:
            errors.append("max_text_length must be >= 1")
        if self.max_matches < 1:
            errors.append("max_matches must be >= 1")
        if self.cache_size < 1:
            errors.append("cache_size must be >= 1")
        if self.min_term_length_for_fuzzy < 2:
            errors.append("min_term_length_for_fuzzy must be >= 2")
        if self.fuzzy_index_max_deletes < 0:
            errors.append("fuzzy_index_max_deletes must be >= 0")
        if self.max_pattern_length < 10:
            errors.append("max_pattern_length must be >= 10")
        if self.max_patterns < 1:
            errors.append("max_patterns must be >= 1")
        if errors:
            raise ValueError("Invalid LibraryConfig: " + "; ".join(errors))


DEFAULT_CONFIG = LibraryConfig()


def severity_weights() -> Dict[Severity, float]:
    """Deterministic weights used by the scoring module (duplicated there)."""
    return {
        Severity.NONE: 0.0,
        Severity.LOW: 0.25,
        Severity.MEDIUM: 0.5,
        Severity.HIGH: 0.8,
        Severity.CRITICAL: 1.0,
    }
