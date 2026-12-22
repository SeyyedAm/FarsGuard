"""Structured analysis results.

Every analysis returns an :class:`AnalysisResult` carrying both text
representations (original + normalized), the decision (is_flagged, overall
severity, confidence — three *separate* concepts), the full match list with
original character offsets, and a per-match explanation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ..config import Severity, DETECTION_METHODS


@dataclass(frozen=True)
class Match:
    """One detected term occurrence, anchored to the ORIGINAL text.

    ``start``/``end`` are character offsets into the original input string
    (inclusive-exclusive) suitable for highlighting; ``normalized_start`` /
    ``normalized_end`` refer to the matching-normalized text.
    """

    term: str
    matched_text: str          # exact slice of the original text
    category: str
    severity: Severity
    method: str                # one of DETECTION_METHODS
    start: int
    end: int
    normalized_start: int
    normalized_end: int
    normalized_match: str
    confidence: float
    flagged: bool
    context_label: str
    context_signals: Tuple[str, ...] = ()
    explanation: str = ""
    detection_detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "matched_text": self.matched_text,
            "category": self.category,
            "severity": self.severity.name,
            "method": self.method,
            "start": self.start,
            "end": self.end,
            "normalized_start": self.normalized_start,
            "normalized_end": self.normalized_end,
            "normalized_match": self.normalized_match,
            "confidence": round(self.confidence, 4),
            "flagged": self.flagged,
            "context_label": self.context_label,
            "context_signals": list(self.context_signals),
            "explanation": self.explanation,
            "detection_detail": self.detection_detail,
        }


@dataclass(frozen=True)
class AnalysisResult:
    """Immutable result of analyzing one text."""

    original_text: str
    normalized_text: str            # display normalization (ZWNJ kept)
    normalized_for_matching: str    # matching normalization (ZWNJ removed)
    is_flagged: bool
    severity: Severity
    confidence: float
    profile_name: str
    matches: List[Match] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    elapsed_ms: float = 0.0
    label: "Optional[str]" = None   # CLEAN / SUSPICIOUS / OFFENSIVE
    error: Optional[str] = None     # set when analysis failed (batch safety)

    # -- derived views --------------------------------------------------------

    @property
    def flagged_matches(self) -> List[Match]:
        return [m for m in self.matches if m.flagged]

    @property
    def categories(self) -> List[str]:
        return sorted({m.category for m in self.matches})

    @property
    def detection_methods(self) -> List[str]:
        return sorted({m.method for m in self.matches if m.method in DETECTION_METHODS})

    @property
    def explanations(self) -> List[str]:
        return [m.explanation for m in self.matches]

    # -- serialization ----------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_text": self.original_text,
            "normalized_text": self.normalized_text,
            "normalized_for_matching": self.normalized_for_matching,
            "is_flagged": self.is_flagged,
            "severity": self.severity.name,
            "confidence": round(self.confidence, 4),
            "profile": self.profile_name,
            "label": self.label,
            "matches": [m.to_dict() for m in self.matches],
            "categories": self.categories,
            "detection_methods": self.detection_methods,
            "warnings": list(self.warnings),
            "elapsed_ms": round(self.elapsed_ms, 3),
            "error": self.error,
        }

    def to_json(self, indent: "Optional[int]" = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


__all__ = ["AnalysisResult", "Match"]
