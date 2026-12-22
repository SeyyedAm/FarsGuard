"""Context analysis: quoted, educational, negated and direct usage."""

import pytest

from farsguard import FarsGuard
from farsguard.detection.context import ContextAnalyzer, ContextLabel
from farsguard.normalization import TextNormalizer


@pytest.fixture()
def guard() -> FarsGuard:
    return FarsGuard()  # MEDIUM by default


class TestQuotedUsage:
    def test_guillemets_kill_match_at_medium(self, guard):
        r = guard.analyze("او گفت «احمق» و خندید")
        assert not r.is_flagged
        assert r.matches[0].context_label == "QUOTED"

    def test_double_quotes_kill_match_at_medium(self, guard):
        r = guard.analyze('او گفت "احمق" و رفت')
        assert not r.is_flagged

    def test_strict_profile_still_flags_quoted(self):
        guard = FarsGuard()
        guard.set_sensitivity("STRICT")
        r = guard.analyze("او گفت «احمق» و خندید")
        assert r.is_flagged

    def test_open_quote_before_match(self, guard):
        r = guard.analyze("این بخشش با «احمق شروع میشه")
        assert not r.is_flagged


class TestEducational:
    def test_strong_marker(self, guard):
        r = guard.analyze("معنی احمق در کتاب لغت چیست؟")
        assert not r.is_flagged
        assert r.matches[0].context_label == "EDUCATIONAL"

    def test_wordlist_style_discussion(self, guard):
        r = guard.analyze("واژه‌نامه: احمق یعنی فرد کم‌هوش")
        assert not r.is_flagged

    def test_two_weak_markers(self, guard):
        r = guard.analyze("درباره یعنی چی... احمق رو تو جمله بذار")
        assert not r.is_flagged

    def test_single_weak_marker_does_not_hide_abuse(self, guard):
        # one weak marker alone is inconclusive: detection stays active
        r = guard.analyze("درباره تو همه می‌دونن احمقی")
        assert r.is_flagged
        assert r.matches[0].context_label in ("UNCERTAIN", "ABUSIVE")


class TestNegation:
    def test_negation_before_match(self, guard):
        r = guard.analyze("لطفا لعنت نگو")
        assert not r.is_flagged
        assert r.matches[0].context_label == "NEGATED"

    def test_negation_after_match(self, guard):
        r = guard.analyze("احمق نگو خواهش می‌کنم")
        assert not r.is_flagged

    def test_negation_does_not_censor_real_abuse(self, guard):
        r = guard.analyze("احمق هستی، همیشه بودی")
        assert r.is_flagged


class TestDirectUsage:
    def test_plain_abuse_is_direct(self, guard):
        r = guard.analyze("تو احمق هستی")
        assert r.matches[0].context_label == "ABUSIVE"
        assert r.is_flagged

    def test_no_false_semantic_claims(self, guard):
        # the analyzer never claims it measured intent: the context label
        # describes the local usage pattern, nothing more
        r = guard.analyze("احمق")
        assert r.matches[0].context_label == "ABUSIVE"
        assert "intent" not in r.matches[0].explanation


class TestAnalyzerInternals:
    def test_labels_enum(self):
        assert {l.value for l in ContextLabel} == {
            "ABUSIVE", "QUOTED", "EDUCATIONAL", "NEGATED", "UNCERTAIN",
        }

    def test_window_exhaustion_is_safe(self):
        normalizer = TextNormalizer()
        analyzer = ContextAnalyzer()
        nt = normalizer.normalize("احمق", keep_zwnj=False)
        assert analyzer.analyze(nt, 0, 4).label is ContextLabel.ABUSIVE

    def test_marker_tables_are_normalized_forms(self):
        # markers must not contain ZWNJ (they are matched against matching-
        # normalized text where ZWNJ is removed)
        from farsguard.detection.context import (
            STRONG_EDUCATIONAL_MARKERS,
            WEAK_EDUCATIONAL_MARKERS,
            NEGATION_MARKERS,
        )

        for marker in STRONG_EDUCATIONAL_MARKERS + WEAK_EDUCATIONAL_MARKERS + NEGATION_MARKERS:
            assert "\u200c" not in marker, marker
