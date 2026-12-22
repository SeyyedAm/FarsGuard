"""Dictionary detection: automaton, boundaries, phrases, suffixes, custom
dictionaries, severity overrides."""

import pytest

from farsguard import FarsGuard
from farsguard.detection.dictionary import AhoCorasick, DictionaryDetector
from farsguard.exceptions import DuplicateEntryError, WordlistError
from farsguard.lexicon.manager import Entry, Lexicon
from farsguard.config import MatchMode, Severity


class TestAhoCorasick:
    def test_finds_all_terms(self):
        ac = AhoCorasick(["کس", "کون", "hello"])
        hits = sorted(ac.scan("کس و کون و hello"))
        assert [(h[2]) for h in hits] == ["کس", "کون", "hello"]

    def test_positions_are_correct(self):
        ac = AhoCorasick(["اب"])
        hits = list(ac.scan("xابyاب"))
        assert hits == [(1, 3, "اب"), (4, 6, "اب")]

    def test_overlapping_terms_via_fail_links(self):
        # "احمد" and "مد" share a suffix; fail links must find both
        ac = AhoCorasick(["احمد", "مد"])
        terms = {h[2] for h in ac.scan("احمد")}
        assert terms == {"احمد", "مد"}

    def test_empty_and_duplicate_terms_ignored(self):
        ac = AhoCorasick(["کس", "کس", ""])
        assert len(ac.terms) == 1


@pytest.fixture()
def guard() -> FarsGuard:
    return FarsGuard()


class TestBoundaries:
    def test_whole_word_match(self, guard):
        assert guard.check("تو احمق هستی")

    def test_embedded_in_word_rejected(self, guard):
        # "احمقانه" (foolish) is a legitimate word containing احمق
        assert not guard.check("رفتار احمقانه نداشت")

    def test_persian_clitic_suffixes_match(self, guard):
        assert guard.check("احمقی هستی")            # + ی
        assert guard.check("احمق‌ها مثل تو")         # + ها (ZWNJ form)
        assert guard.check("احمقه دیگه‌ای")          # colloquial + ه
        assert guard.check("ننتو کجا بودی")          # ننت + و

    def test_stem_mode_matches_any_continuation(self, guard):
        assert not guard.check("بخای مشهدی")  # control: بخای is not in the lexicon
        assert guard.check("گاییدمت دیگه")

    def test_name_like_words_not_flagged_by_exact_terms(self, guard):
        # کس is an EXACT entry now, so the name "کسری" stays clean
        assert not guard.check("اسم کسری قشنگ است")
        # ...and the common word کسالت (weariness) too
        assert not guard.check("کسالت عجیبی دارم")

    def test_compound_entries_catch_inflected_forms(self, guard):
        assert guard.check("کسکش")        # STEM compound entry
        assert guard.check("کسخواری")     # STEM compound entry
        assert guard.check("کسفت‌ها")      # EXACT compound + plural

    def test_exact_entry_rejects_embedded_letters(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_word(term="کس", category="test", severity="HIGH",
                       match_mode="EXACT")
        assert not guard.check("کسری")
        assert guard.check("کس")

    def test_substring_mode_matches_anywhere(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_word(term="مگس", category="test", severity="LOW",
                       match_mode="SUBSTRING")
        assert guard.check("عمومگسک")


class TestPhrases:
    def test_multiword_spaced_form(self, guard):
        assert guard.check("خفه شو دیگه")

    def test_multiword_zwnj_form(self, guard):
        assert guard.check("خفه\u200cشو دیگه")

    def test_multiword_joined_form(self, guard):
        assert guard.check("خفهشو دیگه")

    def test_phrase_with_suffix_not_flagged(self, guard):
        # "خفه شوید" (imperative plural of a real verb) must not match the
        # slang phrase "خفه شو" as a whole
        r = guard.analyze("به مریضی‌ات خفه شوید")
        assert not any(m.term == "خفه شو" for m in r.matches)


class TestCustomDictionary:
    def test_add_and_detect(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_word(term="فروش قلابی", category="scam", severity="HIGH")
        assert guard.check("این یه فروش قلابیه")
        matches = guard.scan("فروش قلابی برنامهدار")
        assert matches and matches[0].category == "scam"

    def test_duplicate_addition_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_word(term="خصوصی")
        with pytest.raises(DuplicateEntryError):
            guard.add_word(term="خصوصی")

    def test_remove_word(self):
        guard = FarsGuard()
        assert guard.check("احمق هستی")
        guard.remove_word("احمق")
        assert not guard.check("احمق هستی")
        assert guard.remove_word("احمق") is False

    def test_update_word_and_severity_override(self):
        guard = FarsGuard()
        guard.set_word_severity("احمق", "CRITICAL")
        r = guard.analyze("تو احمق هستی")
        assert r.severity == Severity.CRITICAL

    def test_invalid_severity_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(WordlistError):
            guard.add_word(term="x", severity="SUPER_BAD")

    def test_disabled_word_not_detected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        guard.add_word(term="تستغ", enabled=False)
        assert not guard.check("این تستغ است")

    def test_empty_term_rejected(self):
        guard = FarsGuard(load_builtin_lexicon=False)
        with pytest.raises(WordlistError):
            guard.add_word(term="   ")


class TestDetectorInternals:
    def test_rebuild_reflects_lexicon(self):
        lexicon = Lexicon()
        detector = DictionaryDetector()
        detector.rebuild(lexicon.entries())
        assert detector.scan("احمق") == []
        lexicon.add("احمق", "insult", "LOW", "EXACT")
        detector.rebuild(lexicon.enabled_entries())
        assert len(detector.scan("احمق")) == 1

    def test_entry_variants(self):
        entry = Entry(
            term="بی\u200cشرف", category="insult", severity=Severity.HIGH,
            match_mode=MatchMode.EXACT, enabled=True, source="test",
        )
        assert entry.variants == ("بیشرف", "بی شرف")

    def test_dictionary_stats(self):
        guard = FarsGuard()
        stats = guard._engine._dictionary.stats()
        assert stats["indexed_variants"] > 50  # 54 entries + spelling variants
        assert stats["automaton_nodes"] > stats["indexed_variants"]
