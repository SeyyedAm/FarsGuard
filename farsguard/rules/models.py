"""Data model for named moderation rules."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict

from ..config import Severity


@dataclass(frozen=True)
class ModerationRule:
    """A named, user-defined moderation rule (regex based).

    Rules are compiled and safety-validated by
    :func:`farsguard.detection.pattern.validate_regex_safety` before they can
    be created, and are always applied on the normalized text.
    """

    name: str
    pattern: str
    compiled: "re.Pattern"
    category: str
    severity: Severity
    enabled: bool
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "pattern": self.pattern,
            "category": self.category,
            "severity": self.severity.name,
            "enabled": self.enabled,
            "description": self.description,
        }


__all__ = ["ModerationRule"]
