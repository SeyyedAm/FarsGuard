"""Library-level counters and batch aggregation helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List

from ..config import Severity

_CACHE_TEXT_LIMIT = 10_000


@dataclass
class LibraryStatistics:
    """Running counters for a FarsGuard engine instance."""

    texts_analyzed: int = 0
    texts_flagged: int = 0
    matches_found: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    total_elapsed_ms: float = 0.0

    def record(self, result: Any, *, from_cache: bool = False) -> None:
        self.texts_analyzed += 1
        if result.is_flagged:
            self.texts_flagged += 1
        if not from_cache:
            self.matches_found += len(result.matches)
        if not from_cache:
            self.total_elapsed_ms += getattr(result, "elapsed_ms", 0.0)

    def record_cache_hit(self) -> None:
        self.cache_hits += 1

    def record_cache_miss(self) -> None:
        self.cache_misses += 1

    def reset(self) -> None:
        for f in self.__dataclass_fields__:
            setattr(self, f, 0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "texts_analyzed": self.texts_analyzed,
            "texts_flagged": self.texts_flagged,
            "matches_found": self.matches_found,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "total_elapsed_ms": round(self.total_elapsed_ms, 3),
        }


def aggregate_results(
    results: Iterable[Any], elapsed_seconds: "float | None" = None
) -> Dict[str, Any]:
    """Aggregate a list of AnalysisResult objects into batch statistics."""
    results = list(results)
    by_severity: Dict[str, int] = {}
    by_category: Dict[str, int] = {}
    by_method: Dict[str, int] = {}
    flagged = 0
    errors = 0
    for r in results:
        if r.error:
            errors += 1
            continue
        if r.is_flagged:
            flagged += 1
            name = r.severity.name
            by_severity[name] = by_severity.get(name, 0) + 1
        for m in r.flagged_matches:
            by_category[m.category] = by_category.get(m.category, 0) + 1
            by_method[m.method] = by_method.get(m.method, 0) + 1
    stats: Dict[str, Any] = {
        "total": len(results),
        "flagged": flagged,
        "errors": errors,
        "by_severity": by_severity,
        "by_category": by_category,
        "by_method": by_method,
    }
    if elapsed_seconds is not None:
        stats["elapsed_seconds"] = round(elapsed_seconds, 4)
        stats["throughput_texts_per_second"] = (
            round(len(results) / elapsed_seconds, 1) if elapsed_seconds > 0 else None
        )
    return stats


__all__ = ["LibraryStatistics", "aggregate_results"]
