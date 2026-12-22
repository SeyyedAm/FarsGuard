"""Deterministic scoring: confidence and severity, kept separate.

Design (documented, no statistical claims):

* **Severity** is the configured classification of a term/rule (NONE..CRITICAL
  weights below) — what the wordlist author asserted about the word.
* **Confidence** is a deterministic 0..1 score for THIS match: a method base
  value multiplied by the context weight from the active sensitivity profile.
  It is NOT a calibrated probability.
* A match is *flagged* when confidence >= the profile's flag threshold AND
  severity >= the profile's severity floor.
* The result's overall severity is the maximum severity among flagged
  matches; the result's confidence is the highest flagged-match confidence,
  slightly boosted (deterministically) when several independent matches
  support the decision.
"""

from __future__ import annotations

from typing import List, Tuple

from ..config import MatchMode, Severity
from ..detection.context import ContextLabel
from ..sensitivity.profiles import SensitivityProfile

SEVERITY_WEIGHTS = {
    Severity.NONE: 0.0,
    Severity.LOW: 0.25,
    Severity.MEDIUM: 0.5,
    Severity.HIGH: 0.8,
    Severity.CRITICAL: 1.0,
}

#: Base confidence per dictionary match mode.
MODE_BASE_CONFIDENCE = {
    MatchMode.EXACT: 0.85,
    MatchMode.STEM: 0.82,
    MatchMode.SUBSTRING: 0.78,
}

#: Base confidence for non-dictionary methods.
METHOD_BASE_CONFIDENCE = {
    "dictionary": 0.85,   # overridden per-mode by MODE_BASE_CONFIDENCE
    "pattern": 0.80,
    "rule": 0.85,
}

#: Deterministic boost applied when a match came from an obfuscation pattern
#: (deliberate disguise makes abusive intent more plausible).
OBFUSCATION_BOOST = 1.10


def confidence_for_fuzzy(similarity_value: float) -> float:
    """Fuzzy matches start less confident; similarity 1.0 would be an exact
    hit that the dictionary engine would have produced instead."""
    return 0.45 + 0.4 * similarity_value


def score_match(
    base_confidence: float,
    context_label: ContextLabel,
    profile: SensitivityProfile,
    *,
    obfuscated: bool = False,
) -> float:
    """Deterministic confidence for one match, in [0, 1]."""
    weight = profile.context_weight(context_label)
    confidence = base_confidence * weight
    if obfuscated:
        confidence *= OBFUSCATION_BOOST
    return max(0.0, min(1.0, confidence))


def score_result(
    confidences: List[float],
    severities: List[Severity],
    profile: SensitivityProfile,
) -> Tuple[bool, Severity, float]:
    """Aggregate per-match scores into (is_flagged, overall severity, confidence)."""
    flagged_confidences: List[float] = []
    flagged_severities: List[Severity] = []
    for conf, sev in zip(confidences, severities):
        if conf >= profile.flag_confidence_threshold and sev >= profile.severity_floor:
            flagged_confidences.append(conf)
            flagged_severities.append(sev)
    if not flagged_confidences:
        return (False, Severity.NONE, 0.0)
    overall_severity = max(flagged_severities)
    top = max(flagged_confidences)
    # deterministic support boost: several independent flagged matches
    confidence = min(0.99, top + 0.05 * (len(flagged_confidences) - 1))
    return (True, overall_severity, confidence)


__all__ = [
    "SEVERITY_WEIGHTS",
    "MODE_BASE_CONFIDENCE",
    "METHOD_BASE_CONFIDENCE",
    "OBFUSCATION_BOOST",
    "confidence_for_fuzzy",
    "score_match",
    "score_result",
]
