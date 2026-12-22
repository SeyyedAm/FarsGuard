"""Batch processing: order, error isolation, progress, statistics, scale."""

import pytest

from farsguard import FarsGuard
from farsguard.batch.processor import BatchProcessor


@pytest.fixture()
def guard() -> FarsGuard:
    return FarsGuard()


class TestOrderAndResults:
    def test_order_is_preserved(self, guard):
        texts = [f"متن شماره {i} احمق" if i % 3 == 0 else f"متن شماره {i}"
                 for i in range(50)]
        results = guard.analyze_many(texts)
        assert len(results) == 50
        for i, r in enumerate(results):
            assert r.original_text == texts[i]

    def test_flagging_pattern(self, guard):
        texts = ["سلام", "احمق", "خوبی؟"]
        results = guard.analyze_many(texts)
        assert [r.is_flagged for r in results] == [False, True, False]

    def test_generator_input_supported(self, guard):
        gen = (t for t in ["سلام", "حرومزاده"])
        report = BatchProcessor(guard).process(gen, batch_size=1)
        assert report.total == 2
        assert report.results[1].is_flagged


class TestErrorIsolation:
    def test_non_string_items_captured_not_fatal(self, guard):
        texts = ["سلام", None, 123, "احمق", ["nested"]]
        results = guard.analyze_many(texts)
        assert len(results) == 5
        assert results[3].is_flagged
        for i in (1, 2, 4):
            assert results[i].error, f"item {i} should carry an error"
            assert not results[i].is_flagged

    def test_error_result_fields(self, guard):
        (result,) = guard.analyze_many([None])
        assert result.error is not None
        assert result.severity.name == "NONE"
        assert result.matches == []
        assert result.profile_name == "MEDIUM"


class TestProgressAndStats:
    def test_progress_callback(self, guard):
        calls = []
        texts = [f"t{i}" for i in range(25)]
        results = guard.analyze_many(texts, batch_size=10,
                                     on_progress=lambda bi, pc, tot: calls.append((bi, pc, tot)))
        assert len(results) == 25
        assert [c[0] for c in calls] == [1, 2, 3]
        assert calls[-1][1] == 25

    def test_stats_aggregation(self, guard):
        texts = ["احمق", "حرومزاده", "سلام", None, "ک ص"]
        report = BatchProcessor(guard).process(texts, batch_size=2)
        stats = report.stats
        assert stats["total"] == 5
        assert stats["errors"] == 1
        assert stats["flagged"] == 3
        assert stats["by_severity"].get("HIGH") == 1      # حرومزاده
        assert stats["by_severity"].get("LOW") == 1       # احمق
        assert stats["by_method"].get("pattern") == 1     # ک ص
        assert "throughput_texts_per_second" in stats
        assert stats["batches"] == 3

    def test_report_properties(self, guard):
        report = BatchProcessor(guard).process(["احمق", None, "سلام"])
        assert report.total == 3
        assert report.flagged_count == 1
        assert report.error_count == 1


class TestScaleAndLimits:
    def test_very_long_input_processed_with_warning(self, guard):
        long_text = "سلام خوبی " * 30000  # 300k chars > 200k cap
        results = guard.analyze_many([long_text, "احمق"])
        assert len(results) == 2
        r = results[0]
        assert any("truncated" in w for w in r.warnings)
        assert results[1].is_flagged

    def test_many_items(self, guard):
        texts = ["متن عادی"] * 500 + ["احمق"] * 20
        results = guard.analyze_many(texts, batch_size=64)
        assert len(results) == 520
        assert sum(1 for r in results if r.is_flagged) == 20

    def test_empty_batch(self, guard):
        report = BatchProcessor(guard).process([])
        assert report.total == 0
        assert report.stats["flagged"] == 0


class TestCachingInBatch:
    def test_repeated_texts_are_cached(self, guard):
        guard.reset_statistics()
        texts = ["احمق هستی"] * 50
        results = guard.analyze_many(texts)
        assert all(r.is_flagged for r in results)
        stats = guard.get_statistics()
        assert stats["cache_hits"] >= 40
        assert stats["texts_analyzed"] == 50
