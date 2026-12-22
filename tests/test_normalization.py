"""Persian Unicode normalization: character variants, ZWNJ, digits, offsets."""

import pytest

from farsguard.config import LibraryConfig
from farsguard.normalization import TextNormalizer
from farsguard.normalization.unicode import is_word_char


@pytest.fixture()
def normalizer() -> TextNormalizer:
    return TextNormalizer()


class TestArabicPersianFolding:
    def test_arabic_yeh_becomes_persian_yeh(self, normalizer):
        nt = normalizer.normalize("يك")
        assert nt.text == "یک"

    def test_arabic_kaf_becomes_persian_kaf(self, normalizer):
        nt = normalizer.normalize("كتاب")
        assert nt.text == "کتاب"

    def test_hamza_variants(self, normalizer):
        nt = normalizer.normalize("أبؤئة")
        assert nt.text == "ابویه"

    def test_mixed_arabic_keyboard_text_is_folded(self, normalizer):
        # A message typed with an Arabic-layout keyboard
        nt = normalizer.normalize("كير توز نه? ي بيشرف")
        assert nt.text == "کیر توز نه? ی بیشرف"

    def test_alef_madda_is_preserved(self, normalizer):
        # آ must NOT be merged with ا (would turn ordinary words into others)
        nt = normalizer.normalize("آشغال")
        assert nt.text == "آشغال"


class TestDigitsAndPunctuation:
    def test_persian_digits(self, normalizer):
        assert normalizer.normalize("۱۲۳").text == "123"

    def test_arabic_digits(self, normalizer):
        assert normalizer.normalize("٠١٢٣").text == "0123"

    def test_punctuation(self, normalizer):
        nt = normalizer.normalize("سلام؟ خوبی، ممنون؛")
        assert nt.text == "سلام? خوبی, ممنون;"


class TestDiacriticsTatweel:
    def test_diacritics_removed(self, normalizer):
        assert normalizer.normalize("سَلَامٌ").text == "سلام"

    def test_tatweel_removed(self, normalizer):
        assert normalizer.normalize("ســـلام").text == "سلام"

    def test_diacritics_inside_matches_still_detected(self):
        from farsguard import FarsGuard

        guard = FarsGuard()
        assert guard.check("حَرامزاده‌ی بلاعاقبه")


class TestZWNJAndZeroWidth:
    def test_display_normalization_keeps_zwnj(self, normalizer):
        assert normalizer.normalize("می‌روم").text == "می\u200cروم"

    def test_matching_normalization_removes_zwnj(self, normalizer):
        assert normalizer.normalize("می‌روم", keep_zwnj=False).text == "میروم"

    def test_bidi_and_zero_width_removed(self, normalizer):
        nt = normalizer.normalize("سل\u200fام\u200bزنده", keep_zwnj=False)
        assert nt.text == "سلامزنده"

    def test_zwnj_used_to_hide_words_does_not_hide_them(self):
        from farsguard import FarsGuard

        guard = FarsGuard()
        # "احمق" hidden with ZWNJ between letters
        assert guard.check("اح\u200cم\u200cق")


class TestRepeatedCharacters:
    def test_long_elongation_collapsed_to_one(self, normalizer):
        assert normalizer.normalize("سلامممممم", keep_zwnj=False).text == "سلام"

    def test_legitimate_doubled_letters_untouched(self, normalizer):
        assert normalizer.normalize("الله", keep_zwnj=False).text == "الله"
        assert normalizer.normalize("شش ماه", keep_zwnj=False).text == "شش ماه"

    def test_elongated_offensive_word_detected(self):
        from farsguard import FarsGuard

        guard = FarsGuard()
        assert guard.check("حشششری هستی")

    def test_double_letter_obfuscation_caught_by_fuzzy(self):
        from farsguard import FarsGuard

        guard = FarsGuard()
        # "حروممزاده" (extra م) is 1 edit away from حرومزاده
        assert guard.check("تو حروممزاده")


class TestWhitespaceAndMixed:
    def test_whitespace_runs_collapsed_and_stripped(self, normalizer):
        assert normalizer.normalize("  سلام    بر   تو   ").text == "سلام بر تو"

    def test_mixed_persian_english(self, normalizer):
        nt = normalizer.normalize("Hello این TEST است", keep_zwnj=False)
        assert nt.text == "hello این test است"

    def test_ordinary_words_are_not_transformed_into_offensive_ones(self):
        from farsguard import FarsGuard

        guard = FarsGuard()
        for clean in ("کوسه", "آکسیژن", "شکسته", "گهواره", "اشغال"):
            assert not guard.check(clean), clean


class TestOffsetMapping:
    def test_offset_mapping_round_trip(self, normalizer):
        original = "قبل از این: بی‌شرف!"
        nt = normalizer.normalize(original, keep_zwnj=False)
        # normalized "بیشرف" starts at 11
        idx = nt.text.index("بیشرف")
        o_start, o_end = nt.span_to_original(idx, idx + 5)
        assert original[o_start:o_end] == "بی‌شرف"

    def test_offsets_skip_removed_diacritics(self, normalizer):
        original = "سَلام دنیا"
        nt = normalizer.normalize(original, keep_zwnj=False)
        assert nt.text.startswith("سلام")
        o_start, o_end = nt.span_to_original(0, 4)
        assert original[o_start:o_end] == "سَلام"

    def test_empty_input(self, normalizer):
        nt = normalizer.normalize("")
        assert nt.text == "" and nt.offsets == ()
        assert nt.span_to_original(0, 0) == (0, 0)

    def test_bytes_rejected(self, normalizer):
        with pytest.raises(TypeError):
            normalizer.normalize(b"sal")


class TestWordChar:
    def test_word_char_classification(self):
        assert is_word_char("م")
        assert is_word_char("a")
        assert is_word_char("5")
        assert not is_word_char(" ")
        assert not is_word_char(".")
        assert not is_word_char("\u200c")  # ZWNJ is not a word char
