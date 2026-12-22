"""The FarsGuard engine: owns the lexicon, detectors, profiles and cache, and
provides the reusable analysis entry points used by the public API."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..config import DEFAULT_CONFIG, LibraryConfig, Severity
from ..detection.classifier import EnsembleClassifier, LABEL_CLEAN
from ..detection.context import ContextAnalyzer
from ..detection.dictionary import DictionaryDetector
from ..detection.fuzzy import FuzzyMatcher
from ..detection.pattern import PatternEngine
from ..lexicon.manager import Lexicon, WordlistManager, load_builtin_lexicon
from ..normalization.text import TextNormalizer
from ..rules.engine import RulesEngine
from ..sensitivity.profiles import ProfileManager, SensitivityProfile
from ..utils.cache import LRUCache
from ..utils.statistics import LibraryStatistics
from .analyzer import Analyzer
from .result import AnalysisResult

#: Results for texts up to this length are memoized in the LRU cache.
CACHE_MAX_TEXT_LENGTH = 10_000


class FarsGuardEngine:
    """Reusable engine: build once, analyze many texts."""

    def __init__(
        self,
        config: "Optional[LibraryConfig]" = None,
        load_builtin: bool = True,
        enable_cache: "Optional[bool]" = None,
    ) -> None:
        self.config = config or DEFAULT_CONFIG
        self.normalizer = TextNormalizer(self.config)
        self.lexicon = Lexicon()
        if load_builtin:
            for entry in load_builtin_lexicon():
                self.lexicon.add(
                    entry.term,
                    entry.category,
                    entry.severity,
                    entry.match_mode,
                    entry.enabled,
                    source=entry.source,
                    replace=True,
                )
        self.wordlists = WordlistManager(self.lexicon, self.config)
        self.patterns = PatternEngine(self.config)
        self.rules = RulesEngine(self.config)
        self.profiles = ProfileManager()

        self._dictionary = DictionaryDetector()
        self._fuzzy = FuzzyMatcher(self.config)
        self._context = ContextAnalyzer(self.config)
        self._classifier = EnsembleClassifier()
        self._analyzer = Analyzer(
            self.config,
            self.normalizer,
            self._dictionary,
            self.patterns,
            self.rules,
            self._fuzzy,
            self._context,
        )

        self.enable_cache = (
            self.config.enable_cache if enable_cache is None else enable_cache
        )
        self._cache: "Optional[LRUCache]" = (
            LRUCache(self.config.cache_size) if self.enable_cache else None
        )
        self._built_versions: Tuple[int, int, int] = (-1, -1, -1)
        self.current_profile: str = "MEDIUM"
        self.statistics = LibraryStatistics()
        self._ensure_built()

    # -- building ---------------------------------------------------------------

    def _ensure_built(self) -> None:
        versions = (
            self.lexicon.version,
            self.patterns.version,
            self.rules.version,
        )
        if versions != self._built_versions:
            entries = self.lexicon.entries()
            self._dictionary.rebuild(entries)
            self._fuzzy.rebuild(entries)
            self._built_versions = versions
            if self._cache is not None:
                self._cache.clear()

    # -- sensitivity ------------------------------------------------------------

    def set_sensitivity(self, profile: "str | SensitivityProfile") -> SensitivityProfile:
        prof = self.profiles.get(profile)
        self.current_profile = prof.name
        return prof

    # -- analysis ----------------------------------------------------------------

    def analyze(self, text: str, profile: "Optional[str | SensitivityProfile]" = None) -> AnalysisResult:
        prof = (
            self.profiles.get(profile)
            if profile is not None
            else self.profiles.get(self.current_profile)
        )
        return self._analyze_item(text, prof)

    def analyze_many(
        self,
        texts: Iterable[Any],
        profile: "Optional[str | SensitivityProfile]" = None,
    ) -> List[AnalysisResult]:
        """Analyze a list of texts, preserving order; one failing item never
        crashes the batch (its result carries an ``error`` field)."""
        prof = (
            self.profiles.get(profile)
            if profile is not None
            else self.profiles.get(self.current_profile)
        )
        self._ensure_built()
        results: List[AnalysisResult] = []
        for text in texts:
            results.append(self._analyze_item_safe(text, prof))
        return results

    def _analyze_item(self, text: Any, prof: SensitivityProfile) -> AnalysisResult:
        """Single-item analysis with memoization; exceptions propagate."""
        self._ensure_built()
        cache_key: "Optional[Tuple]" = None
        if (
            self._cache is not None
            and isinstance(text, str)
            and len(text) <= CACHE_MAX_TEXT_LENGTH
        ):
            cache_key = (text, prof.name, self._built_versions)
            cached = self._cache.get(cache_key)
            if cached is not None:
                self.statistics.record_cache_hit()
                self.statistics.record(cached, from_cache=True)
                return cached
            self.statistics.record_cache_miss()
        result = self._analyze_with_label(text, prof)
        if self._cache is not None and cache_key is not None and result.error is None:
            self._cache.put(cache_key, result)
        self.statistics.record(result)
        return result

    def _analyze_item_safe(self, text: Any, prof: SensitivityProfile) -> AnalysisResult:
        """Batch-safe variant: captures per-item failures instead of raising."""
        try:
            return self._analyze_item(text, prof)
        except Exception as exc:  # noqa: BLE001 - batch isolation by design
            result = self._error_result(text, prof, exc)
            self.statistics.record(result)
            return result

    def _analyze_with_label(self, text: Any, prof: SensitivityProfile) -> AnalysisResult:
        result = self._analyzer.analyze(text, prof)
        label = self._classifier.label(result)
        return replace(result, label=label)

    def _error_result(
        self, text: Any, prof: SensitivityProfile, exc: Exception
    ) -> AnalysisResult:
        return AnalysisResult(
            original_text=text if isinstance(text, str) else repr(text),
            normalized_text="",
            normalized_for_matching="",
            is_flagged=False,
            severity=Severity.NONE,
            confidence=0.0,
            profile_name=prof.name,
            matches=[],
            warnings=[],
            elapsed_ms=0.0,
            label=LABEL_CLEAN,
            error=f"{type(exc).__name__}: {exc}",
        )

    # -- introspection ------------------------------------------------------------

    def describe(self) -> Dict[str, Any]:
        self._ensure_built()
        return {
            "version_profile": self.current_profile,
            "lexicon": self.lexicon.summary(),
            "dictionary": self._dictionary.stats(),
            "fuzzy_indexed_terms": self._fuzzy.indexed_terms,
            "patterns": len(self.patterns.list_patterns()),
            "rules": len(self.rules.list_rules()),
            "profiles": self.profiles.list_names(),
            "cache": self._cache.stats() if self._cache else {"enabled": False},
            "statistics": self.statistics.to_dict(),
        }

    def get_statistics(self) -> Dict[str, Any]:
        return self.statistics.to_dict()

    def reset_statistics(self) -> None:
        self.statistics.reset()
        if self._cache is not None:
            self._cache.clear()


__all__ = ["FarsGuardEngine", "CACHE_MAX_TEXT_LENGTH"]
