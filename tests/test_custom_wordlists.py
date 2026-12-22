"""Custom wordlist system: import/export/validation/duplicate handling."""

import json

import pytest

from farsguard import FarsGuard
from farsguard.exceptions import DuplicateEntryError, WordlistError
from farsguard.lexicon.manager import Lexicon, WordlistManager, entry_key


@pytest.fixture()
def guard() -> FarsGuard:
    return FarsGuard(load_builtin_lexicon=False)


class TestJsonImport:
    def test_list_format(self, guard, tmp_path):
        p = tmp_path / "words.json"
        p.write_text(
            json.dumps([
                {"term": "کلمه زشت", "category": "custom", "severity": "HIGH"},
                {"term": "speranto_x", "severity": "LOW"},
            ], ensure_ascii=False),
            encoding="utf-8",
        )
        report = guard.load_wordlist(p)
        assert report.imported == 2
        assert guard.check("این کلمه زشت بود")
        assert not guard.check("speranto_y")

    def test_entries_object_format(self, guard, tmp_path):
        p = tmp_path / "words.json"
        p.write_text(
            json.dumps({"entries": [{"term": "واژه بی‌ادبانه"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        assert guard.load_wordlist(p).imported == 1

    def test_term_mapping_format(self, guard, tmp_path):
        p = tmp_path / "words.json"
        p.write_text(
            json.dumps({"specialterm": {"severity": "CRITICAL"}, "plainterm": None},
                       ensure_ascii=False),
            encoding="utf-8",
        )
        assert guard.load_wordlist(p).imported == 2
        assert guard.lexicon.get("specialterm").severity.name == "CRITICAL"

    def test_invalid_json(self, guard, tmp_path):
        p = tmp_path / "broken.json"
        p.write_text("{not json", encoding="utf-8")
        with pytest.raises(WordlistError, match="invalid JSON"):
            guard.load_wordlist(p)

    def test_missing_file(self, guard, tmp_path):
        with pytest.raises(WordlistError, match="not found"):
            guard.load_wordlist(tmp_path / "nope.json")

    def test_empty_file(self, guard, tmp_path):
        p = tmp_path / "empty.json"
        p.write_text("[]", encoding="utf-8")
        with pytest.raises(WordlistError, match="no entries"):
            guard.load_wordlist(p)


class TestCsvTxtImport:
    def test_csv_with_header(self, guard, tmp_path):
        p = tmp_path / "words.csv"
        p.write_text(
            "term,category,severity,match_mode,enabled\n"
            "واژه اول,scam,HIGH,EXACT,true\n"
            "word2,custom,LOW,EXACT,false\n",
            encoding="utf-8",
        )
        report = guard.load_wordlist(p)
        assert report.imported == 2
        assert guard.lexicon.get("واژه اول").category == "scam"
        assert guard.lexicon.get("word2").enabled is False

    def test_csv_without_header(self, guard, tmp_path):
        p = tmp_path / "words.csv"
        p.write_text("ترم یک,insult,HIGH\n", encoding="utf-8")
        guard.load_wordlist(p)
        assert guard.lexicon.get("ترم یک").severity.name == "HIGH"

    def test_tsv_detection_by_extension(self, guard, tmp_path):
        p = tmp_path / "words.tsv"
        p.write_text("term\tcategory\nترم تی\tspam\n", encoding="utf-8")
        guard.load_wordlist(p)
        assert guard.lexicon.get("ترم تی").category == "spam"

    def test_txt_with_comments_and_tabs(self, guard, tmp_path):
        p = tmp_path / "words.txt"
        p.write_text(
            "# comment line\n"
            "ساده\n"
            "دومید? \n"
            "سوم\tspam\tHIGH\n",
            encoding="utf-8",
        )
        report = guard.load_wordlist(p)
        assert report.imported == 3
        assert guard.lexicon.get("سوم").category == "spam"

    def test_utf8_bom_tolerated(self, guard, tmp_path):
        p = tmp_path / "bom.csv"
        p.write_text("term\nقلمرو\n", encoding="utf-8-sig")
        guard.load_wordlist(p)
        assert guard.lexicon.has("قلمرو")

    def test_unsupported_format(self, guard, tmp_path):
        p = tmp_path / "words.xlsx"
        p.write_bytes(b"not a wordlist")
        with pytest.raises(WordlistError, match="unsupported"):
            guard.load_wordlist(p)


class TestValidationErrors:
    @pytest.mark.parametrize("entry", [
        {"category": "no-term"},
        {"term": "", },
        {"term": "x", "severity": "TERRIBLE"},
        {"term": "x", "match_mode": "FUZZY_ALL"},
        {"term": "x", "enabled": "maybe"},
        {"term": 123},
    ])
    def test_invalid_entries_rejected(self, guard, tmp_path, entry):
        p = tmp_path / "bad.json"
        p.write_text(json.dumps([entry], ensure_ascii=False), encoding="utf-8")
        with pytest.raises(WordlistError):
            guard.load_wordlist(p)

    def test_all_errors_aggregated(self, guard, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text(
            json.dumps([{"term": "ok1"}, {"severity": "HIGH"},
                        {"term": "ok2", "severity": "WRONG"}], ensure_ascii=False),
            encoding="utf-8",
        )
        with pytest.raises(WordlistError, match="2 invalid"):
            guard.load_wordlist(p)

    def test_validate_clean_lexicon(self, guard, tmp_path):
        p = tmp_path / "ok.json"
        p.write_text(json.dumps([{"term": "fine"}], ensure_ascii=False),
                     encoding="utf-8")
        guard.load_wordlist(p)
        assert guard.validate_wordlist() == []


class TestDuplicateHandling:
    def test_in_file_duplicates_rejected(self, guard, tmp_path):
        p = tmp_path / "dup.json"
        p.write_text(
            json.dumps([{"term": "تکرار"}, {"term": "تکرار"}], ensure_ascii=False),
            encoding="utf-8",
        )
        with pytest.raises(WordlistError, match="duplicate terms"):
            guard.load_wordlist(p)

    def test_in_file_duplicates_deduped_on_request(self, guard, tmp_path):
        p = tmp_path / "dup.json"
        p.write_text(
            json.dumps([{"term": "تکرار"}, {"term": "تکرار"}], ensure_ascii=False),
            encoding="utf-8",
        )
        report = guard.load_wordlist(p, dedupe=True)
        assert report.imported == 1
        assert report.skipped_duplicates == 1

    def test_zwnj_and_spaced_forms_are_the_same_key(self):
        assert entry_key("بی\u200cشرف") == entry_key("بیشرف")
        lexicon = Lexicon()
        lexicon.add("بی\u200cشرف", "insult", "HIGH", "EXACT")
        with pytest.raises(DuplicateEntryError):
            lexicon.add("بیشرف", "insult", "HIGH", "EXACT")

    def test_conflicting_reimport_never_overwrites_silently(self, guard, tmp_path):
        p = tmp_path / "conflict.json"
        p.write_text(
            json.dumps([{"term": "احمق", "severity": "CRITICAL",
                         "category": "insult"}], ensure_ascii=False),
            encoding="utf-8",
        )
        guard.add_word(term="احمق", severity="LOW", category="insult")
        with pytest.raises(WordlistError, match="conflict"):
            guard.load_wordlist(p)
        assert guard.lexicon.get("احمق").severity.name == "LOW"
        report = guard.load_wordlist(p, replace=True)
        assert report.updated == 1
        assert guard.lexicon.get("احمق").severity.name == "CRITICAL"

    def test_identical_reimport_is_idempotent(self, guard, tmp_path):
        p = tmp_path / "same.json"
        p.write_text(
            json.dumps([{"term": "احمق", "severity": "LOW", "category": "insult"}],
                       ensure_ascii=False),
            encoding="utf-8",
        )
        first = guard.load_wordlist(p)
        second = guard.load_wordlist(p)
        assert first.imported == 1
        assert second.imported == 0
        assert second.skipped_duplicates == 1


class TestExport:
    def test_json_roundtrip(self, guard, tmp_path):
        guard.add_word(term="دور_round", category="t", severity="HIGH")
        out = tmp_path / "out.json"
        assert guard.export_wordlist(out) >= 1
        data = json.loads(out.read_text(encoding="utf-8"))
        assert any(e["term"] == "دور_round" for e in data["entries"])

    def test_csv_and_txt_export(self, guard, tmp_path):
        guard.add_word(term="دور_round", category="t", severity="HIGH")
        csv_out = tmp_path / "out.csv"
        txt_out = tmp_path / "out.txt"
        guard.export_wordlist(csv_out, format="csv")
        guard.export_wordlist(txt_out, format="txt")
        assert "term,category" in csv_out.read_text(encoding="utf-8")
        assert "دور_round\tt\tHIGH" in txt_out.read_text(encoding="utf-8")

    def test_export_never_overwrites_silently(self, guard, tmp_path):
        out = tmp_path / "existing.json"
        out.write_text("keep me", encoding="utf-8")
        with pytest.raises(WordlistError, match="already exists"):
            guard.export_wordlist(out)
        assert out.read_text(encoding="utf-8") == "keep me"
        guard.export_wordlist(out, overwrite=True)
        assert "entries" in out.read_text(encoding="utf-8")

    def test_unsupported_export_format(self, guard, tmp_path):
        with pytest.raises(WordlistError, match="unsupported"):
            guard.export_wordlist(tmp_path / "out.parquet")


class TestBuiltInLoad:
    def test_builtin_lexicon_loads(self):
        guard = FarsGuard()
        summary = guard._engine.lexicon.summary()
        assert summary["total"] == 57
        assert summary["by_category"]["sexual"] >= 10
        assert summary["by_severity"]["CRITICAL"] >= 5

    def test_builtin_loads_from_package_data_path(self):
        from farsguard.lexicon.manager import BUILTIN_LEXICON_PATH

        assert BUILTIN_LEXICON_PATH.exists()
