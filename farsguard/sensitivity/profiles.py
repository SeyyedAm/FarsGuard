"""Sensitivity profiles: the single knob that tunes the whole detector.

A profile bundles every threshold that controls detection behaviour:

* ``flag_confidence_threshold`` — a match is flagged when its confidence
  reaches this value;
* ``min_severity`` — matches below this configured severity are never flagged;
* fuzzy matching on/off, minimum similarity, and length-based distance rules;
* pattern scanning on/off;
* context multipliers applied to matches found in quoted / educational /
  negated contexts;
* ``require_context_check`` — set to ``False`` to treat every context the same
  (multiplier 1.0).

Four built-in profiles are provided (LOW, MEDIUM, HIGH, STRICT) and custom
profiles can be registered at runtime. STRICT maximizes configured coverage
and is expected to produce more false positives; LOW only flags explicit,
high-confidence, high-severity matches.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Tuple, Union

from ..config import Severity
from ..exceptions import SensitivityError
from ..detection.context import ContextLabel

_CONTEXT_KEYS = ("QUOTED", "EDUCATIONAL", "NEGATED")


@dataclass(frozen=True)
class SensitivityProfile:
    """Immutable bundle of detection thresholds."""

    name: str
    description: str = ""
    flag_confidence_threshold: float = 0.75
    min_severity: "Severity | str" = Severity.LOW
    fuzzy_enabled: bool = True
    fuzzy_min_similarity: float = 0.87
    fuzzy_distance_rules: Tuple[Tuple[int, int], ...] = ((6, 1),)
    fuzzy_min_token_length: int = 4
    patterns_enabled: bool = True
    context_weights: Dict[str, float] = field(
        default_factory=lambda: {"QUOTED": 0.55, "EDUCATIONAL": 0.6, "NEGATED": 0.65}
    )
    require_context_check: bool = True

    def __post_init__(self) -> None:
        problems = []
        if not isinstance(self.name, str) or not self.name.strip():
            problems.append("name must be a non-empty string")
        if not 0.0 < self.flag_confidence_threshold <= 1.0:
            problems.append("flag_confidence_threshold must be in (0, 1]")
        if not 0.0 <= self.fuzzy_min_similarity <= 1.0:
            problems.append("fuzzy_min_similarity must be in [0, 1]")
        if self.fuzzy_min_token_length < 1:
            problems.append("fuzzy_min_token_length must be >= 1")
        for min_len, dist in self.fuzzy_distance_rules:
            if min_len < 1 or dist < 1:
                problems.append(
                    f"fuzzy_distance_rules entries must have min_len>=1 and dist>=1, "
                    f"got {(min_len, dist)}"
                )
        for key, weight in self.context_weights.items():
            if key not in _CONTEXT_KEYS:
                problems.append(
                    f"context_weights key {key!r} invalid; expected one of {_CONTEXT_KEYS}"
                )
            if not 0.0 <= weight <= 1.0:
                problems.append(
                    f"context weight for {key!r} must be in [0, 1], got {weight}"
                )
        if problems:
            raise SensitivityError(
                f"Invalid sensitivity profile {self.name!r}: " + "; ".join(problems)
            )

    # -- helpers ---------------------------------------------------------------

    def fuzzy_max_distance(self, token_length: int) -> int:
        """Highest accepted edit distance for a token of the given length."""
        best = 0
        for min_len, dist in self.fuzzy_distance_rules:
            if token_length >= min_len:
                best = max(best, dist)
        return best

    def context_weight(self, label: ContextLabel) -> float:
        """Confidence multiplier for a context label."""
        if not self.require_context_check:
            return 1.0
        if label in (ContextLabel.ABUSIVE, ContextLabel.UNCERTAIN):
            return 1.0
        return self.context_weights.get(label.value, 1.0)

    @property
    def severity_floor(self) -> Severity:
        if isinstance(self.min_severity, Severity):
            return self.min_severity
        return Severity.from_string(self.min_severity)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "flag_confidence_threshold": self.flag_confidence_threshold,
            "min_severity": self.severity_floor.name,
            "fuzzy_enabled": self.fuzzy_enabled,
            "fuzzy_min_similarity": self.fuzzy_min_similarity,
            "fuzzy_distance_rules": [list(r) for r in self.fuzzy_distance_rules],
            "fuzzy_min_token_length": self.fuzzy_min_token_length,
            "patterns_enabled": self.patterns_enabled,
            "context_weights": dict(self.context_weights),
            "require_context_check": self.require_context_check,
        }

    def with_overrides(self, **overrides) -> "SensitivityProfile":
        """Return a copy with the given fields replaced (for custom profiles)."""
        return replace(self, **overrides)


# ---------------------------------------------------------------------------
# Built-in profiles
# ---------------------------------------------------------------------------

BUILTIN_PROFILES: Dict[str, SensitivityProfile] = {
    "LOW": SensitivityProfile(
        name="LOW",
        description=(
            "Only explicit, high-confidence, high-severity matches: exact "
            "dictionary hits of HIGH/CRITICAL terms. Fuzzy and pattern "
            "detection are disabled and quoting/educational context kills "
            "matches. May miss disguised content."
        ),
        flag_confidence_threshold=0.82,
        min_severity=Severity.HIGH,
        fuzzy_enabled=False,
        patterns_enabled=False,
        context_weights={"QUOTED": 0.3, "EDUCATIONAL": 0.35, "NEGATED": 0.4},
    ),
    "MEDIUM": SensitivityProfile(
        name="MEDIUM",
        description=(
            "Balanced everyday moderation: exact dictionary matching, one-edit "
            "fuzzy for longer words, obfuscation patterns, and context-aware "
            "confidence reduction."
        ),
        flag_confidence_threshold=0.75,
        min_severity=Severity.LOW,
        fuzzy_enabled=True,
        fuzzy_min_similarity=0.87,
        fuzzy_distance_rules=((6, 1),),
        patterns_enabled=True,
        context_weights={"QUOTED": 0.55, "EDUCATIONAL": 0.6, "NEGATED": 0.65},
    ),
    "HIGH": SensitivityProfile(
        name="HIGH",
        description=(
            "More aggressive detection of suspicious variations: lower "
            "confidence threshold, distance 1 from 5 characters and distance 2 "
            "from 9 characters. Expect more false positives."
        ),
        flag_confidence_threshold=0.6,
        min_severity=Severity.LOW,
        fuzzy_enabled=True,
        fuzzy_min_similarity=0.8,
        fuzzy_distance_rules=((5, 1), (9, 2)),
        patterns_enabled=True,
        context_weights={"QUOTED": 0.7, "EDUCATIONAL": 0.75, "NEGATED": 0.8},
    ),
    "STRICT": SensitivityProfile(
        name="STRICT",
        description=(
            "Maximum configured coverage: lowest confidence threshold and the "
            "most permissive fuzzy rules. Expect noticeably more false "
            "positives; intended for high-risk channels with human review."
        ),
        flag_confidence_threshold=0.45,
        min_severity=Severity.LOW,
        fuzzy_enabled=True,
        fuzzy_min_similarity=0.75,
        fuzzy_distance_rules=((5, 1), (7, 2)),
        patterns_enabled=True,
        context_weights={"QUOTED": 0.85, "EDUCATIONAL": 0.9, "NEGATED": 0.95},
    ),
}


class ProfileManager:
    """Lookup/registration of sensitivity profiles."""

    def __init__(self) -> None:
        self._custom: Dict[str, SensitivityProfile] = {}

    def get(self, profile: "Union[str, SensitivityProfile, dict]") -> SensitivityProfile:
        if isinstance(profile, SensitivityProfile):
            return profile
        if isinstance(profile, dict):
            if "name" not in profile:
                raise SensitivityError("profile dict requires a 'name' field")
            return SensitivityProfile(**profile)
        if isinstance(profile, str):
            key = profile.strip().upper()
            if key in BUILTIN_PROFILES:
                return BUILTIN_PROFILES[key]
            if key in self._custom:
                return self._custom[key]
            raise SensitivityError(
                f"unknown sensitivity profile {profile!r}; available: "
                + ", ".join(self.list_names())
            )
        raise SensitivityError(
            f"profile must be a str, SensitivityProfile or dict, got "
            f"{type(profile).__name__}"
        )

    def register(
        self, profile: "Union[SensitivityProfile, dict]", *, replace: bool = False
    ) -> SensitivityProfile:
        if isinstance(profile, dict):
            profile = SensitivityProfile(**profile)
        if not isinstance(profile, SensitivityProfile):
            raise SensitivityError(
                f"expected SensitivityProfile or dict, got {type(profile).__name__}"
            )
        key = profile.name.strip().upper()
        if key in BUILTIN_PROFILES and not replace:
            raise SensitivityError(
                f"{profile.name!r} collides with a built-in profile name; "
                "pick a different name or pass replace=True"
            )
        if key in self._custom and not replace:
            raise SensitivityError(
                f"custom profile {profile.name!r} already registered; "
                "pass replace=True to override"
            )
        self._custom[key] = profile
        return profile

    def remove(self, name: str) -> bool:
        key = name.strip().upper()
        return self._custom.pop(key, None) is not None

    def list_names(self) -> List[str]:
        return sorted(list(BUILTIN_PROFILES) + list(self._custom))

    def describe_all(self) -> Dict[str, str]:
        out = {name: prof.description for name, prof in BUILTIN_PROFILES.items()}
        out.update({n: p.description for n, p in self._custom.items()})
        return out


__all__ = [
    "SensitivityProfile",
    "ProfileManager",
    "BUILTIN_PROFILES",
]
