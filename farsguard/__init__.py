"""FarsGuard — advanced offline-first Persian text moderation library.

Quick start::

    from farsguard import FarsGuard

    guard = FarsGuard()
    result = guard.analyze("متن فارسی نمونه")
    print(result.is_flagged)
    print(result.severity)
    print(result.matches)

The public surface is the :class:`FarsGuard` facade; it delegates to
:mod:`farsguard.core.engine` and keeps the rest of the package internal.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, List, Optional, Union

from .batch.processor import BatchProcessor, BatchReport
from .config import (
    LIBRARY_VERSION,
    DEFAULT_CONFIG,
    LibraryConfig,
    MatchMode,
    Severity,
    SUGGESTED_CATEGORIES,
)
from .core.engine import FarsGuardEngine
from .core.result import AnalysisResult, Match
from .exceptions import (
    ConfigurationError,
    DuplicateEntryError,
    FarsGuardError,
    InvalidPatternError,
    SensitivityError,
    WordlistError,
)
from .lexicon.manager import ImportReport, Lexicon, WordlistManager
from .sensitivity.profiles import BUILTIN_PROFILES, ProfileManager, SensitivityProfile

__version__ = LIBRARY_VERSION

__all__ = [
    "FarsGuard",
    "AnalysisResult",
    "Match",
    "Severity",
    "MatchMode",
    "SensitivityProfile",
    "SUGGESTED_CATEGORIES",
    "FarsGuardError",
    "ConfigurationError",
    "WordlistError",
    "DuplicateEntryError",
    "InvalidPatternError",
    "SensitivityError",
    "LibraryConfig",
    "BatchReport",
    "ImportReport",
    "__version__",
]


class FarsGuard:
    """Public facade: analyze, filter, scan and manage wordlists/profiles.

    Instances are reusable and cache results for repeated identical inputs
    (see ``LibraryConfig.enable_cache``). All methods are synchronous and
    offline; the library never performs network access.
    """

    def __init__(
        self,
        sensitivity: "Union[str, SensitivityProfile, dict]" = "MEDIUM",
        config: "Optional[LibraryConfig]" = None,
        load_builtin_lexicon: bool = True,
        enable_cache: "Optional[bool]" = None,
    ) -> None:
        self._engine = FarsGuardEngine(
            config=config,
            load_builtin=load_builtin_lexicon,
            enable_cache=enable_cache,
        )
        self.set_sensitivity(sensitivity)

    # ------------------------------------------------------------------ core

    def analyze(self, text: str) -> AnalysisResult:
        """Full analysis: flags, severity, confidence, matches, offsets."""
        return self._engine.analyze(text)

    def check(self, text: str) -> bool:
        """``True`` when the text is flagged under the active profile."""
        return self._engine.analyze(text).is_flagged

    def scan(self, text: str) -> List[Match]:
        """Detected matches only (with original-text offsets)."""
        return self._engine.analyze(text).matches

    def filter(self, text: str, replacement: str = "*") -> str:
        """Return ``text`` with *flagged* matches masked.

        Each flagged match's characters are replaced by ``replacement`` so
        length and offsets are preserved. Unflagged text is returned intact.
        """
        result = self._engine.analyze(text)
        if not result.flagged_matches or result.error:
            return text
        spans = sorted((m.start, m.end) for m in result.flagged_matches)
        merged: List[List[int]] = []
        for start, end in spans:
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        chars = list(text)
        for start, end in merged:
            for i in range(start, min(end, len(chars))):
                chars[i] = replacement[0] if replacement else "*"
        return "".join(chars)

    def analyze_many(
        self,
        texts: Iterable[Any],
        batch_size: "Optional[int]" = None,
        on_progress: "Optional[Any]" = None,
    ) -> List[AnalysisResult]:
        """Batch analysis preserving order; failures are captured per item."""
        processor = self._batch_processor()
        return processor.analyze_list(
            texts, batch_size=batch_size, on_progress=on_progress
        )

    # ------------------------------------------------------------ sensitivity

    def set_sensitivity(self, profile: "Union[str, SensitivityProfile, dict]") -> SensitivityProfile:
        """Switch the active profile (``"LOW"``/``"MEDIUM"``/``"HIGH"``/
        ``"STRICT"``, a custom profile object, or a dict)."""
        return self._engine.set_sensitivity(profile)

    @property
    def sensitivity(self) -> str:
        return self._engine.current_profile

    def register_profile(self, profile: "Union[SensitivityProfile, dict]", *, replace: bool = False) -> SensitivityProfile:
        """Register a custom sensitivity profile."""
        return self._engine.profiles.register(profile, replace=replace)

    def list_profiles(self) -> List[str]:
        return self._engine.profiles.list_names()

    # -------------------------------------------------------------- wordlists

    def add_word(
        self,
        term: str,
        category: str = "custom",
        severity: "Union[Severity, str]" = "MEDIUM",
        match_mode: "Union[MatchMode, str]" = "EXACT",
        enabled: bool = True,
    ) -> None:
        """Add a word/phrase to the lexicon (raises on duplicates)."""
        self._engine.lexicon.add(term, category, severity, match_mode, enabled)

    def remove_word(self, term: str) -> bool:
        return self._engine.lexicon.remove(term)

    def update_word(self, term: str, **fields: Any) -> None:
        """Update category/severity/match_mode/enabled of an existing term."""
        self._engine.lexicon.update(term, **fields)

    def set_word_severity(self, term: str, severity: "Union[Severity, str]") -> None:
        """Developer override of a single term's severity."""
        self._engine.lexicon.set_severity(term, severity)

    def list_words(self) -> List[dict]:
        return [e.to_dict() for e in self._engine.lexicon.entries()]

    def load_wordlist(
        self,
        path: "Union[str, Path]",
        replace: bool = False,
        dedupe: bool = False,
    ) -> ImportReport:
        """Import a JSON/CSV/TSV/TXT wordlist (UTF-8). Never overwrites
        conflicting entries unless ``replace=True``."""
        report = self._engine.wordlists.import_file(path, replace=replace, dedupe=dedupe)
        return report

    def export_wordlist(
        self,
        path: "Union[str, Path]",
        overwrite: bool = False,
        format: "Optional[str]" = None,
    ) -> int:
        return self._engine.wordlists.export_file(path, overwrite=overwrite, format=format)

    def validate_wordlist(self) -> List[str]:
        return self._engine.wordlists.validate()

    # ----------------------------------------------------------- patterns/rules

    @property
    def rules(self):
        """Advanced: direct access to the :class:`RulesEngine`."""
        return self._engine.rules

    @property
    def patterns(self):
        """Advanced: direct access to the :class:`PatternEngine`."""
        return self._engine.patterns

    @property
    def lexicon(self) -> Lexicon:
        """Advanced: direct read access to the lexicon store."""
        return self._engine.lexicon

    def add_pattern(
        self,
        name: str,
        pattern: str,
        category: str = "custom",
        severity: "Union[Severity, str]" = "MEDIUM",
        description: str = "",
    ) -> None:
        """Register a custom regex pattern (validated for safety first)."""
        self._engine.patterns.add(
            name, pattern, category=category, severity=severity, description=description
        )

    def add_rule(
        self,
        name: str,
        pattern: str,
        category: str = "custom",
        severity: "Union[Severity, str]" = "MEDIUM",
        description: str = "",
    ) -> None:
        """Register a named moderation rule (regex, always applied)."""
        self._engine.rules.add_rule(
            name, pattern, category=category, severity=severity, description=description
        )

    # ------------------------------------------------------------- statistics

    def get_statistics(self) -> dict:
        return self._engine.get_statistics()

    def reset_statistics(self) -> None:
        self._engine.reset_statistics()

    def describe(self) -> dict:
        return self._engine.describe()

    # ------------------------------------------------------------------ internal

    def _batch_processor(self) -> BatchProcessor:
        return BatchProcessor(self._engine, default_batch_size=100)

    def __repr__(self) -> str:  # pragma: no cover - display helper
        return (
            f"FarsGuard(version={__version__!r}, sensitivity="
            f"{self._engine.current_profile!r}, lexicon_terms={len(self._engine.lexicon)})"
        )
