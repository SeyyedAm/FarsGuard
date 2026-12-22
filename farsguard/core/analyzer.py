"""The analyzer: orchestrates normalization + all detection components and
builds the final :class:`AnalysisResult` with original-text offsets."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Tuple

from ..config import (
    DEFAULT_CONFIG,
    LibraryConfig,
    Severity,
)
from ..detection.context import ContextAnalyzer, ContextAssessment
from ..detection.dictionary import DictionaryDetector
from ..detection.fuzzy import FuzzyMatcher
from ..detection.pattern import PatternEngine
from ..normalization.text import NormalizedText, TextNormalizer
from ..normalization.unicode import is_word_char
from ..rules.engine import RulesEngine
from ..sensitivity.profiles import SensitivityProfile
from .result import AnalysisResult, Match
from .scoring import (
    MODE_BASE_CONFIDENCE,
    METHOD_BASE_CONFIDENCE,
    confidence_for_fuzzy,
    score_match,
    score_result,
)


@dataclass
class _Candidate:
    """Internal, pre-scoring detection candidate in normalized space."""

    start: int
    end: int
    term: str
    matched_norm: str
    category: str
    severity: Severity
    method: str
    base_confidence: float
    detail: str
    obfuscated: bool = False


class Analyzer:
    """Reusable analyzer over a fixed configuration and detector set."""

    def __init__(
        self,
        config: LibraryConfig,
        normalizer: TextNormalizer,
        dictionary: DictionaryDetector,
        patterns: PatternEngine,
        rules: RulesEngine,
        fuzzy: FuzzyMatcher,
        context: ContextAnalyzer,
    ) -> None:
        self.config = config
        self._normalizer = normalizer
        self._dictionary = dictionary
        self._patterns = patterns
        self._rules = rules
        self._fuzzy = fuzzy
        self._context = context

    # -- public ---------------------------------------------------------------

    def analyze(self, text: str, profile: SensitivityProfile) -> AnalysisResult:
        started = time.perf_counter()
        if not isinstance(text, str):
            raise TypeError(
                f"analyze() expects str, got {type(text).__name__}; "
                "decode bytes explicitly before analysis"
            )
        warnings: List[str] = []
        working = text
        if len(text) > self.config.max_text_length:
            working = text[: self.config.max_text_length]
            warnings.append(
                f"input truncated from {len(text)} to {self.config.max_text_length} "
                "characters for analysis; the remainder was NOT scanned"
            )

        display, matching = self._normalizer.normalize_pair(working)
        norm_text = matching.text

        raw: List[_Candidate] = []

        # 1) dictionary (always) — primary scan on the matching form
        for cand in self._dictionary.scan(norm_text):
            raw.append(
                _Candidate(
                    start=cand.start,
                    end=cand.end,
                    term=cand.entry.term,
                    matched_norm=norm_text[cand.start : cand.end],
                    category=cand.entry.category,
                    severity=cand.entry.severity,
                    method="dictionary",
                    base_confidence=MODE_BASE_CONFIDENCE[cand.entry.match_mode],
                    detail=(
                        f"term={cand.entry.term!r} mode={cand.entry.match_mode.name} "
                        f"variant={cand.variant!r} source={cand.entry.source}"
                    ),
                )
            )

        # 1b) dictionary on the separator-stripped projection of the matching
        #     form: catches punctuation-hidden obfuscation ("ک.صفت") while the
        #     regular boundary logic still blocks embedded legit words
        #     ("کسالت", "آکسیژن"). Spaces are kept so words never merge with
        #     their neighbours; spans are mapped back to matching space.
        stripped_chars: List[str] = []
        stripped_idx: List[int] = []
        for mi, ch in enumerate(norm_text):
            if is_word_char(ch) or ch == " ":
                stripped_chars.append(ch)
                stripped_idx.append(mi)
        stripped_text = "".join(stripped_chars)
        if stripped_text != norm_text:
            for cand in self._dictionary.scan(stripped_text):
                m_start = stripped_idx[cand.start]
                m_end = stripped_idx[cand.end - 1] + 1
                raw.append(
                    _Candidate(
                        start=m_start,
                        end=m_end,
                        term=cand.entry.term,
                        matched_norm=norm_text[m_start:m_end],
                        category=cand.entry.category,
                        severity=cand.entry.severity,
                        method="dictionary",
                        base_confidence=MODE_BASE_CONFIDENCE[cand.entry.match_mode],
                        detail=(
                            f"term={cand.entry.term!r} "
                            f"mode={cand.entry.match_mode.name} "
                            f"variant={cand.variant!r} (separator-stripped scan)"
                        ),
                    )
                )

        # 2) obfuscation patterns (profile-controlled)
        if profile.patterns_enabled:
            for start, end, entry, matched in self._patterns.scan(norm_text):
                raw.append(
                    _Candidate(
                        start=start,
                        end=end,
                        term=entry.name,
                        matched_norm=matched,
                        category=entry.category,
                        severity=entry.severity,
                        method="pattern",
                        base_confidence=METHOD_BASE_CONFIDENCE["pattern"],
                        detail=f"pattern={entry.name!r} builtin={entry.builtin}",
                        obfuscated=True,
                    )
                )

        # 3) named custom rules (always — explicit developer configuration)
        for start, end, rule, matched in self._rules.scan(norm_text):
            raw.append(
                _Candidate(
                    start=start,
                    end=end,
                    term=rule.name,
                    matched_norm=matched,
                    category=rule.category,
                    severity=rule.severity,
                    method="rule",
                    base_confidence=METHOD_BASE_CONFIDENCE["rule"],
                    detail=f"rule={rule.name!r} regex={rule.pattern!r}",
                )
            )

        # 4) fuzzy (profile-controlled, token-based, skips already-matched spans)
        if profile.fuzzy_enabled:
            exclude = [(c.start, c.end) for c in raw]
            fuzzy_cache: "dict[str, tuple | None]" = {}
            for tok_start, tok_end, word in matching.tokens():
                if word in fuzzy_cache:
                    hit = fuzzy_cache[word]
                else:
                    hit = self._fuzzy.best_match(word, profile)
                    fuzzy_cache[word] = hit
                if hit is None:
                    continue
                if any(tok_start < e and s < tok_end for s, e in exclude):
                    continue
                term, entry, sim = hit
                raw.append(
                    _Candidate(
                        start=tok_start,
                        end=tok_end,
                        term=entry.term,
                        matched_norm=word,
                        category=entry.category,
                        severity=entry.severity,
                        method="fuzzy",
                        base_confidence=confidence_for_fuzzy(sim),
                        detail=f"token={word!r} ~= term={term!r} similarity={sim:.2f}",
                    )
                )

        selected, capped = self._select(raw)
        if capped:
            warnings.append(
                f"match cap reached ({self.config.max_matches}); lower-severity "
                "matches beyond the cap were dropped"
            )

        matches: List[Match] = []
        confidences: List[float] = []
        severities: List[Severity] = []
        for cand in sorted(selected, key=lambda c: (c.start, c.end)):
            assessment = self._context.analyze(matching, cand.start, cand.end)
            confidence = score_match(
                cand.base_confidence,
                assessment.label,
                profile,
                obfuscated=cand.obfuscated,
            )
            flagged = (
                confidence >= profile.flag_confidence_threshold
                and cand.severity >= profile.severity_floor
            )
            o_start, o_end = matching.span_to_original(cand.start, cand.end)
            explanation = self._explain(cand, assessment, confidence, flagged, o_start, o_end)
            matches.append(
                Match(
                    term=cand.term,
                    matched_text=text[o_start:o_end],
                    category=cand.category,
                    severity=cand.severity,
                    method=cand.method,
                    start=o_start,
                    end=o_end,
                    normalized_start=cand.start,
                    normalized_end=cand.end,
                    normalized_match=cand.matched_norm,
                    confidence=confidence,
                    flagged=flagged,
                    context_label=assessment.label.value,
                    context_signals=assessment.signals,
                    explanation=explanation,
                    detection_detail=cand.detail,
                )
            )
            confidences.append(confidence)
            severities.append(cand.severity)

        is_flagged, overall_severity, overall_confidence = score_result(
            confidences, severities, profile
        )
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return AnalysisResult(
            original_text=text,
            normalized_text=display.text,
            normalized_for_matching=norm_text,
            is_flagged=is_flagged,
            severity=overall_severity,
            confidence=overall_confidence,
            profile_name=profile.name,
            matches=matches,
            warnings=warnings,
            elapsed_ms=elapsed_ms,
        )

    # -- internals --------------------------------------------------------------

    def _select(self, raw: List[_Candidate]) -> Tuple[List[_Candidate], bool]:
        """Resolve overlaps deterministically and enforce the match cap.

        Candidates are grouped by transitive overlap (a linear sweep over
        start-sorted spans) and the best candidate of each group — highest
        severity, then longest, then earliest — is kept. O(n log n).
        """
        if not raw:
            return [], False
        ordered = sorted(raw, key=lambda c: (c.start, c.end))
        selected: List[_Candidate] = []
        group: List[_Candidate] = []
        group_end = -1

        def close_group() -> None:
            if group:
                best = min(
                    group,
                    key=lambda c: (
                        -int(c.severity),
                        -(c.end - c.start),
                        c.start,
                        c.term,
                    ),
                )
                selected.append(best)
                group.clear()

        for cand in ordered:
            if group and cand.start >= group_end:
                close_group()
                group_end = -1
            group.append(cand)
            if cand.end > group_end:
                group_end = cand.end
        close_group()

        capped = len(selected) > self.config.max_matches
        if capped:
            selected.sort(
                key=lambda c: (
                    -int(c.severity),
                    -(c.end - c.start),
                    c.start,
                    c.term,
                )
            )
            selected = selected[: self.config.max_matches]
        return selected, capped

    def _explain(
        self,
        cand: _Candidate,
        assessment: ContextAssessment,
        confidence: float,
        flagged: bool,
        o_start: int,
        o_end: int,
    ) -> str:
        label = assessment.label.value
        signals = (
            "; ".join(assessment.signals) if assessment.signals else "no relativizing context signals"
        )
        if cand.method == "dictionary":
            what = f"dictionary match of term {cand.term!r} ({cand.detail})"
        elif cand.method == "pattern":
            what = (
                f"obfuscation pattern match ({cand.detail}), "
                f"matched normalized text {cand.matched_norm!r}"
            )
        elif cand.method == "rule":
            what = f"custom rule match ({cand.detail}), matched text {cand.matched_norm!r}"
        else:  # fuzzy
            what = f"approximate match ({cand.detail})"
        return (
            f"{what}; category={cand.category}, severity={cand.severity.name}; "
            f"context={label} ({signals}); original chars {o_start}-{o_end}; "
            f"confidence={confidence:.2f}; flagged={flagged}."
        )


__all__ = ["Analyzer"]
