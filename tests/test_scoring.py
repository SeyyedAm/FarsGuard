"""Deterministic scoring: severity and confidence as separate concepts."""

import pytest

from farsguard import FarsGuard, Severity
from farsguard.config import MatchMode
from farsguard.core.scoring import (
    SEVERITY_WEIGHTS,
    MODE_BASE_CONFIDENCE,
    confidence_for_fuzzy,
    score_match,
    score_result,
)
from farsguard.sensitivity.profiles import BUILTIN_PROFILES
from farsguard.detection.context import ContextLabel


class TestSeverityWeights:
    def test_monotonic_weights(self):
        weights = [SEVERITY_WEIGHTS[s] for s in Severity]
        assert weights == sorted(weights)

    def test_none_weight_is_zero(self):
        assert SEVERITY_WEIGHTS[Severity.NONE] == 0.0


class TestMatchConfidence:
    def test_mode_confidence_ordering(self):
        assert (
            MODE_BASE_CONFIDENCE[MatchMode.EXACT]
            > MODE_BASE_CONFIDENCE[MatchMode.STEM]
            > MODE_BASE_CONFIDENCE[MatchMode.SUBSTRING]
        )

    def test_quoted_context_reduces_confidence(self):
        profile = BUILTIN_PROFILES["MEDIUM"]
        direct = score_match(0.85, ContextLabel.ABUSIVE, profile)
        quoted = score_match(0.85, ContextLabel.QUOTED, profile)
        assert direct == 0.85
        assert quoted < direct

    def test_confidence_clamped_to_unit_interval(self):
        profile = BUILTIN_PROFILES["STRICT"]
        for label in ContextLabel:
            c = score_match(1.0, label, profile, obfuscated=True)
            assert 0.0 <= c <= 1.0

    def test_obfuscation_boost(self):
        profile = BUILTIN_PROFILES["MEDIUM"]
        plain = score_match(0.80, ContextLabel.ABUSIVE, profile)
        boosted = score_match(0.80, ContextLabel.ABUSIVE, profile, obfuscated=True)
        assert boosted > plain

    def test_fuzzy_confidence_formula(self):
        assert confidence_for_fuzzy(1.0) == pytest.approx(0.85)
        assert confidence_for_fuzzy(0.75) == pytest.approx(0.45 + 0.4 * 0.75)


class TestResultAggregation:
    def test_no_flags(self):
        profile = BUILTIN_PROFILES["MEDIUM"]
        flagged, severity, confidence = score_result(
            [0.5, 0.6], [Severity.HIGH, Severity.MEDIUM], profile
        )
        assert flagged is False
        assert severity == Severity.NONE
        assert confidence == 0.0

    def test_flags_take_max_severity_and_confidence(self):
        profile = BUILTIN_PROFILES["MEDIUM"]
        flagged, severity, confidence = score_result(
            [0.9, 0.85], [Severity.LOW, Severity.HIGH], profile
        )
        assert flagged is True
        assert severity == Severity.HIGH
        assert confidence == pytest.approx(0.95)  # max + support boost, capped

    def test_support_boost_capped_at_099(self):
        profile = BUILTIN_PROFILES["MEDIUM"]
        _, _, confidence = score_result(
            [0.99, 0.99, 0.99], [Severity.HIGH] * 3, profile
        )
        assert confidence <= 0.99

    def test_low_severity_below_floor_never_flags(self):
        profile = BUILTIN_PROFILES["LOW"]  # min_severity=HIGH
        flagged, _, _ = score_result([0.95], [Severity.LOW], profile)
        assert flagged is False


class TestSeparationOfConcepts:
    def test_confident_low_severity_match_flags_but_stays_low(self):
        guard = FarsGuard()
        r = guard.analyze("تو احمق هستی")  # LOW-severity insult
        assert r.is_flagged
        assert r.severity == Severity.LOW
        assert r.confidence >= 0.75

    def test_low_confidence_critical_match_not_flagged(self):
        guard = FarsGuard()
        # critical term in a quoted context at MEDIUM: confidence drops below
        # the threshold while severity stays CRITICAL -> not flagged
        r = guard.analyze("او گفت «کس» و ادامه داد")
        m = r.matches[0]
        assert m.severity == Severity.CRITICAL
        assert not m.flagged
        assert not r.is_flagged
        assert r.severity == Severity.NONE

    def test_multiple_matches_boost_confidence_not_severity_semantics(self):
        guard = FarsGuard()
        r = guard.analyze("احمق خنگ عوضی")
        assert r.is_flagged
        assert r.confidence >= max(m.confidence for m in r.matches) - 1e-9
