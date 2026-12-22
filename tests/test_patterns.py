"""Pattern detection: built-in obfuscation patterns, regex safety, caps."""

import pytest

from farsguard import FarsGuard
from farsguard.detection.pattern import (
    PatternEngine,
    validate_regex_safety,
    DEFAULT_OBFUSCATION_ROOTS,
)
from farsguard.exceptions import (
    DuplicateEntryError,
    InvalidPatternError,
)
from farsguard.config import LibraryConfig, DEFAULT_CONFIG


class TestBuiltinObfuscationPatterns:
    @pytest.fixture()
    def guard(self) -> FarsGuard:
        return FarsGuard()

    @pytest.mark.parametrize("text", [
        "این ک ص فت رو دیدی",
        "این ک-ص-فت رو دیدی",
        "این ک_ص فت رو دیدی",
        "این ک.صفت رو دیدی",
        "کص",           # bare root (also caught by the dictionary)
        "ک ص",          # separated
        "کــ ص",        # separated with elongation leftover spaces
    ])
    def test_separated_roots_detected(self, guard, text):
        assert guard.check(text), text

    def test_ordinary_words_not_touched_by_patterns(self, guard):
        for clean in ("آکسیژن", "شکسته", "مسکن", "کوره", "کسالت", "دکون؟ کلاسیک"):
            assert not guard.check(clean), clean

    def test_pattern_match_reports_method_and_boost(self, guard):
        r = guard.analyze("بگو ک ص نکن")
        pattern_matches = [m for m in r.matches if m.method == "pattern"]
        assert pattern_matches, r.matches
        m = pattern_matches[0]
        assert m.term.startswith("builtin_obfuscation_")
        assert "obfuscation" in m.detection_detail or "pattern=" in m.detection_detail

    def test_patterns_cover_all_configured_roots(self, guard):
        names = {p.name for p in guard.patterns.list_patterns()}
        for root in DEFAULT_OBFUSCATION_ROOTS:
            assert f"builtin_obfuscation_{root}" in names

    def test_builtin_pattern_cannot_be_removed_but_can_be_disabled(self, guard):
        name = f"builtin_obfuscation_{DEFAULT_OBFUSCATION_ROOTS[0]}"
        with pytest.raises(InvalidPatternError):
            guard.patterns.remove(name)
        assert guard.patterns.set_enabled(name, False)
        assert not guard.check("ک ص")
        guard.patterns.set_enabled(name, True)
        assert guard.check("ک ص")


class TestUserPatterns:
    def test_valid_user_pattern_detects(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_pattern("links", r"https?://\S+", category="spam", severity="HIGH")
        r = guard.analyze("ببین https://spam.example.ir/x")
        assert r.is_flagged
        assert r.matches[0].term == "links"
        assert r.matches[0].method == "pattern"
        assert r.matches[0].start == 5

    def test_invalid_regex_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("broken", r"([unclosed")

    def test_catastrophic_backtracking_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("nested", r"(a+)+$")
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("stacked", r"ab**")
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("counted", r"x{2}{3}")

    def test_too_long_pattern_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("long", "a" * 400)

    def test_empty_name_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(InvalidPatternError):
            guard.add_pattern("  ", r"x")

    def test_duplicate_name_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_pattern("dup", r"x")
        with pytest.raises(DuplicateEntryError):
            guard.add_pattern("dup", r"y")

    def test_disabled_pattern_not_scanned(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_pattern("muted", r"zzz", severity="HIGH")
        guard.patterns.set_enabled("muted", False)
        assert not guard.check("zzz")

    def test_validate_regex_safety_accepts_normal_patterns(self):
        compiled = validate_regex_safety(r"\d{3}-\d{4}")
        assert compiled.search("tel 123-4567")

    def test_non_string_pattern_rejected(self):
        with pytest.raises(InvalidPatternError):
            validate_regex_safety(123)

    def test_match_cap_enforced(self):
        config = LibraryConfig(max_matches=2)
        engine = PatternEngine(config)
        engine.add("vowels", r"a", category="t", severity="LOW")
        hits = engine.scan("a" * 100)
        assert len(hits) <= config.max_matches


class TestRegexOnRealTexts:
    def test_url_rule(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.rules.add_rule("block_url", r"https?://\S+",
                             category="spam", severity="MEDIUM")
        assert guard.check("لینک https://x.ir گذاشتم اینجا")
        assert not guard.check("متن عادی بدون لینک")

    def test_rule_zero_width_match_ignored(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.rules.add_rule("bad", r"Z*", category="t", severity="LOW")
        assert not guard.check("plain text")  # Z* matches empty → ignored
