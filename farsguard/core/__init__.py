"""FarsGuard core: result model, deterministic scoring, the analyzer and the
reusable engine."""

from .engine import FarsGuardEngine
from .result import AnalysisResult, Match
from .scoring import (
    MODE_BASE_CONFIDENCE,
    SEVERITY_WEIGHTS,
    confidence_for_fuzzy,
    score_match,
    score_result,
)

__all__ = [
    "FarsGuardEngine",
    "AnalysisResult",
    "Match",
    "SEVERITY_WEIGHTS",
    "MODE_BASE_CONFIDENCE",
    "confidence_for_fuzzy",
    "score_match",
    "score_result",
]
