"""Deterministic ensemble aggregation of detector outputs.

This module combines the per-match confidences/severities produced by the
analyzer into the final text-level decision. It is a **rule-based ensemble**,
not a statistical machine-learning classifier: no external labeled dataset
was available offline (see docs/dataset_policy.md), so no training happens
here and no probability calibration is claimed. Confidence values are
deterministic scores on a 0..1 scale, kept strictly separate from severity.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import Severity

if TYPE_CHECKING:  # pragma: no cover
    from ..core.result import AnalysisResult

#: Text-level labels produced by :class:`EnsembleClassifier`.
LABEL_CLEAN = "CLEAN"
LABEL_SUSPICIOUS = "SUSPICIOUS"
LABEL_OFFENSIVE = "OFFENSIVE"


class EnsembleClassifier:
    """Aggregates scored matches into a final, explainable decision."""

    def label(self, result: "AnalysisResult") -> str:
        """CLEAN / SUSPICIOUS / OFFENSIVE for an already-scored result."""
        if result.is_flagged and result.severity >= Severity.HIGH:
            return LABEL_OFFENSIVE
        if result.is_flagged:
            return LABEL_SUSPICIOUS
        # not flagged, but near-threshold matches make the text suspicious
        for match in result.matches:
            if match.confidence >= 0.5:
                return LABEL_SUSPICIOUS
        return LABEL_CLEAN

    def summarize(self, result: "AnalysisResult") -> str:
        """One-paragraph human-readable explanation of the decision."""
        if not result.matches:
            return (
                f"No dictionary, pattern, fuzzy or rule matches; "
                f"decision={self.label(result)}."
            )
        flagged = result.flagged_matches
        parts = [
            f"decision={self.label(result)}",
            f"profile={result.profile_name}",
            f"matches={len(result.matches)}",
        ]
        if flagged:
            parts.append(
                f"flagged={len(flagged)} "
                f"(max severity={result.severity.name}, "
                f"confidence={result.confidence:.2f})"
            )
            methods = sorted({m.method for m in flagged})
            parts.append("detection methods=" + ",".join(methods))
        else:
            best = max(result.matches, key=lambda m: m.confidence)
            parts.append(
                f"no match reached the flag threshold "
                f"(highest confidence={best.confidence:.2f} for "
                f"{best.term!r} in context={best.context_label})"
            )
        return "; ".join(parts) + "."


__all__ = [
    "EnsembleClassifier",
    "LABEL_CLEAN",
    "LABEL_SUSPICIOUS",
    "LABEL_OFFENSIVE",
]
