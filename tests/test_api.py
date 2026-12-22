"""Public API surface, result fields, offsets, edge cases, false positives
and false negatives."""

import json

import pytest

from farsguard import (
    FarsGuard,
    AnalysisResult,
    Match,
    Severity,
    __version__,
)
from farsguard.exceptions import WordlistError


@pytest.fixture()
def guard() -> FarsGuard:
    return FarsGuard()


class TestSpecExamples:
    def test_documented_usage_pattern(self):
        guard = FarsGuard()
        result = guard.analyze("متن فارسی نمونه")
        assert isinstance(result, AnalysisResult)
        assert isinstance(result.is_flagged, bool)
        assert isinstance(result.severity, Severity)
        assert isinstance(result.matches, list)

    def test_check(self, guard):
        assert guard.check("تو احمق هستی") is True
        assert guard.check("سلام حالت چطوره") is False

    def test_scan(self, guard):
        matches = guard.scan("حرومزاده اینجا")
        assert len(matches) == 1
        assert isinstance(matches[0], Match)
        assert matches[0].severity == Severity.HIGH

    def test_filter(self, guard):
        text = "سلام تو احمق هستی ولی حرومزاده نیستی"
        filtered = guard.filter(text)
        assert len(filtered) == len(text)  # offsets preserved
        assert "احمق" not in filtered and "حرومزاده" not in filtered
        assert "سلام تو" in filtered and "ولی" in filtered

    def test_filter_clean_text_unchanged(self, guard):
        assert guard.filter("متن تمیز") == "متن تمیز"

    def test_analyze_many(self, guard):
        results = guard.analyze_many(["سلام", "احمق"])
        assert [r.is_flagged for r in results] == [False, True]

    def test_add_word_spec_signature(self, guard):
        guard.add_word(term="example_term", category="custom", severity="HIGH")
        assert guard.check("این example_term است")

    def test_load_wordlist_spec_signature(self, guard, tmp_path):
        p = tmp_path / "custom_words.json"
        p.write_text(json.dumps([{"term": "کلمه سفارشی"}], ensure_ascii=False),
                     encoding="utf-8")
        report = guard.load_wordlist(str(p))
        assert report.imported == 1

    def test_set_sensitivity(self, guard):
        guard.set_sensitivity("STRICT")
        assert guard.sensitivity == "STRICT"


class TestResultFields:
    def test_all_specified_fields_present(self, guard):
        r = guard.analyze("تو احمق هستی")
        assert isinstance(r.original_text, str)
        assert isinstance(r.normalized_text, str)
        assert isinstance(r.normalized_for_matching, str)
        assert r.is_flagged is True
        assert r.severity == Severity.LOW
        assert 0.0 < r.confidence <= 1.0
        assert r.profile_name == "MEDIUM"
        assert len(r.matches) == 1
        assert r.categories == ["insult"]
        assert r.detection_methods == ["dictionary"]
        assert len(r.explanations) == 1
        assert "dictionary match" in r.explanations[0]

    def test_match_fields(self, guard):
        m = guard.analyze("تو احمق هستی").matches[0]
        assert m.term == "احمق"
        assert m.matched_text == "احمق"
        assert m.category == "insult"
        assert m.method == "dictionary"
        assert m.context_label in ("ABUSIVE", "UNCERTAIN")
        assert isinstance(m.flagged, bool)
        assert m.explanation

    def test_to_dict_and_json_roundtrip(self, guard):
        r = guard.analyze("تو حرومزاده هستی")
        d = r.to_dict()
        assert d["severity"] == "HIGH"
        assert json.loads(r.to_json())["is_flagged"] is True

    def test_both_text_representations_preserved(self, guard):
        original = "می‌روم ببینم"
        r = guard.analyze(original)
        assert r.original_text == original
        assert r.normalized_text == "می\u200cروم ببینم"      # display: ZWNJ kept
        assert r.normalized_for_matching == "میروم ببینم"    # matching: ZWNJ removed


class TestOffsets:
    def test_offset_in_middle_of_text(self, guard):
        text = "این یک پیام تستی است: احمق! بعدش هم ادامه دارد"
        r = guard.analyze(text)
        m = r.matches[0]
        assert text[m.start:m.end] == "احمق"

    def test_offsets_with_zwnj_in_original(self, guard):
        text = "اولش نیست ولی این بی‌شرف آخرشه"
        r = guard.analyze(text)
        m = r.matches[0]
        assert text[m.start:m.end] == "بی‌شرف"
        assert m.normalized_match == "بیشرف"

    def test_offsets_with_arabic_variant_input(self, guard):
        text = "كلا بي\u200cشرف"
        r = guard.analyze(text)
        m = r.matches[0]
        assert text[m.start:m.end] == "بي\u200cشرف"

    def test_multiple_matches_ordered(self, guard):
        text = "احمق و خنگ و عوضی"
        spans = [(m.start, m.end) for m in guard.analyze(text).matches]
        assert spans == sorted(spans)
        for s, e in spans:
            assert text[s:e] in ("احمق", "خنگ", "عوضی")


class TestEdgeCases:
    def test_empty_input(self, guard):
        r = guard.analyze("")
        assert r.is_flagged is False
        assert r.matches == []
        assert r.severity == Severity.NONE
        assert r.confidence == 0.0

    def test_whitespace_only(self, guard):
        r = guard.analyze("   \n\t  ")
        assert r.is_flagged is False

    def test_bytes_rejected(self, guard):
        with pytest.raises(TypeError):
            guard.analyze(b"\xd8\xa7\xd8\xad\xd9\x85\xd9\x82")

    def test_none_rejected_by_analyze(self, guard):
        with pytest.raises(TypeError):
            guard.analyze(None)

    def test_digits_only(self, guard):
        assert not guard.check("۱۲۳۴۵ 67890")

    def test_very_long_input(self, guard):
        text = "سلام " * 40000  # 200k chars
        r = guard.analyze(text)
        assert r.is_flagged is False

    def test_text_beyond_cap_truncated(self):
        from farsguard.config import LibraryConfig

        tiny = FarsGuard(config=LibraryConfig(max_text_length=50))
        r = tiny.analyze("سلام " * 20)
        assert any("truncated" in w for w in r.warnings)


class TestFalsePositives:
    @pytest.mark.parametrize("text", [
        "مگه میگم؟",
        "دیگه چی؟",
        "تخم مرغ پختم برای صبحانه",
        "هیزم برای شومینه آوردم",
        "کوسه ماهی توی آکواریوم بود",
        "آکسیژن لازم داریم",
        "شکسته نباشه!",
        "این کلاس خیلی سخت است",
        "بازی اینتر میلان دیدی؟",
        "خودکار قرمز داری؟",
        "اشغال فلسطین محکوم است",
        "سلام خوبی؟ چطوری؟",
        "he is a class act",
    ])
    def test_common_words_are_clean(self, guard, text):
        assert not guard.check(text), text


class TestFalseNegatives:
    @pytest.mark.parametrize("text", [
        "این ک ص فت زدن چیه",       # separator obfuscation
        "تو حشششری هستی",            # elongation
        "بیشرف",                     # joined variant without ZWNJ
        "بي\u200cشرف",               # Arabic keyboard variant
        "می\u200cکشمت دیگه",         # ZWNJ threat phrase
        "جاکش‌ها",                   # plural suffix
        "what the fuck",             # English
        "همه گفتن nigger",           # mixed language
    ])
    def test_disguises_are_still_caught(self, guard, text):
        assert guard.check(text), text


class TestLibraryIntrospection:
    def test_version(self):
        assert __version__ == "0.1.0"

    def test_repr(self, guard):
        assert "FarsGuard" in repr(guard)
        assert "0.1.0" in repr(guard)

    def test_describe(self, guard):
        d = guard.describe()
        assert d["lexicon"]["total"] == 57
        assert set(d["profiles"]) >= {"LOW", "MEDIUM", "HIGH", "STRICT"}
        assert d["patterns"] >= 5

    def test_statistics_and_cache(self, guard):
        guard.reset_statistics()
        r1 = guard.analyze("احمق")
        r2 = guard.analyze("احمق")
        assert r1.is_flagged and r2.is_flagged
        assert r1.confidence == r2.confidence  # deterministic
        stats = guard.get_statistics()
        assert stats["texts_analyzed"] == 2
        assert stats["cache_hits"] == 1
        guard.reset_statistics()
        assert guard.get_statistics()["texts_analyzed"] == 0

    def test_disable_cache(self):
        no_cache = FarsGuard(enable_cache=False)
        no_cache.analyze("احمق")
        no_cache.analyze("احمق")
        assert no_cache.get_statistics()["cache_hits"] == 0

    def test_list_words(self, guard):
        words = guard.list_words()
        assert len(words) == 57
        assert {"term", "category", "severity", "match_mode", "enabled"} <= set(words[0])

    def test_invalid_wordlist_load_raises_clear_error(self, guard, tmp_path):
        p = tmp_path / "x.json"
        p.write_text("[]", encoding="utf-8")
        with pytest.raises(WordlistError):
            guard.load_wordlist(p)
