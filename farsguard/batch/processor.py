"""Efficient batch analysis with order preservation, per-item error isolation,
progress callbacks and aggregate statistics."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from ..core.engine import FarsGuardEngine
from ..core.result import AnalysisResult
from ..utils.statistics import aggregate_results

ProgressCallback = Callable[[int, int, Optional[int]], None]


@dataclass
class BatchReport:
    """Results of a batch run plus aggregate statistics."""

    results: List[AnalysisResult]
    stats: Dict[str, Any] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def flagged_count(self) -> int:
        return sum(1 for r in self.results if r.is_flagged)

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.results if r.error)

    def __str__(self) -> str:  # pragma: no cover - display helper
        return (
            f"BatchReport(total={self.total}, flagged={self.flagged_count}, "
            f"errors={self.error_count})"
        )


class BatchProcessor:
    """Chunked batch processing over an engine.

    - input order is preserved 1:1 in ``results``;
    - a failing item produces an ``AnalysisResult`` with an ``error`` field
      instead of crashing the batch;
    - ``on_progress(batch_index, processed_count, total)`` is called after
      every chunk (``total`` is ``None`` for plain iterables of unknown length).
    """

    def __init__(self, engine: Any, default_batch_size: int = 100) -> None:
        # Accept either the FarsGuard facade or the raw FarsGuardEngine.
        if not hasattr(engine, "_analyze_item_safe"):
            engine = getattr(engine, "_engine", None)
        if engine is None or not hasattr(engine, "_analyze_item_safe"):
            raise TypeError(
                "engine must be a FarsGuard or FarsGuardEngine instance"
            )
        if default_batch_size < 1:
            raise ValueError("default_batch_size must be >= 1")
        self._engine = engine
        self.default_batch_size = default_batch_size

    def process(
        self,
        texts: Iterable[Any],
        *,
        batch_size: "Optional[int]" = None,
        profile: "Optional[str]" = None,
        on_progress: "Optional[ProgressCallback]" = None,
    ) -> BatchReport:
        if batch_size is not None and batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        chunk_size = batch_size or self.default_batch_size
        prof = (
            self._engine.profiles.get(profile)
            if profile is not None
            else self._engine.profiles.get(self._engine.current_profile)
        )
        self._engine._ensure_built()

        results: List[AnalysisResult] = []
        chunk: List[Any] = []
        batch_index = 0
        started = time.perf_counter()
        total: "Optional[int]" = None
        try:
            total = len(texts)  # type: ignore[arg-type]
        except TypeError:
            total = None

        for text in texts:
            chunk.append(text)
            if len(chunk) >= chunk_size:
                batch_index += 1
                self._run_chunk(chunk, prof, results)
                chunk = []
                if on_progress is not None:
                    on_progress(batch_index, len(results), total)
        if chunk:
            batch_index += 1
            self._run_chunk(chunk, prof, results)
            if on_progress is not None:
                on_progress(batch_index, len(results), total)

        elapsed = time.perf_counter() - started
        stats = aggregate_results(results, elapsed)
        stats["batch_size"] = chunk_size
        stats["batches"] = batch_index
        return BatchReport(results=results, stats=stats)

    def analyze_list(
        self,
        texts: Iterable[Any],
        *,
        batch_size: "Optional[int]" = None,
        profile: "Optional[str]" = None,
        on_progress: "Optional[ProgressCallback]" = None,
    ) -> List[AnalysisResult]:
        """Convenience wrapper returning only the results, in input order."""
        return self.process(
            texts, batch_size=batch_size, profile=profile, on_progress=on_progress
        ).results

    # -- internals ---------------------------------------------------------------

    def _run_chunk(
        self,
        chunk: List[Any],
        profile: Any,
        out: List[AnalysisResult],
    ) -> None:
        engine = self._engine
        for text in chunk:
            out.append(engine._analyze_item_safe(text, profile))


__all__ = ["BatchProcessor", "BatchReport", "ProgressCallback"]
