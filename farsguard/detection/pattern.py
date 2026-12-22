"""Pattern-based detection with regex safety controls.

The engine ships a small set of built-in "obfuscation" patterns that tolerate
punctuation/spacing between the characters of critical roots (e.g. ``"ک ص"``,
``"ک-ص"``). User patterns are validated before use: length caps, compile
checks, and heuristics against catastrophic backtracking. ``re`` cannot be
given a hard timeout in Python, so the remaining protection is: text-length
cap, per-text match caps, and pattern review — this limitation is documented
rather than hidden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ..config import DEFAULT_CONFIG, LibraryConfig, MatchMode, Severity
from ..exceptions import DuplicateEntryError, InvalidPatternError

#: Roots that get a built-in separator-tolerant obfuscation pattern. Chosen to
#: be narrow (critical/high-severity roots only) so ordinary words are never
#: touched; the dictionary engine handles ordinary inflected forms.
DEFAULT_OBFUSCATION_ROOTS: Tuple[str, ...] = ("کص", "کس", "کون", "گایید", "جنده")

#: underscore is a word character for `re`, so it must be allowed explicitly
#: in the separator class between obfuscated letters.
_SEPARATOR = r"(?:[^\w]|_){0,2}"

#: Heuristics for pathological (nested / stacked quantifier) patterns.
_DANGEROUS_PATTERN_HEURISTICS: Tuple[Tuple[str, str], ...] = (
    (r"\([^()]*[+*]\)[+*{]", "nested quantifier like (X*)*"),
    (r"\([^()]*[+*]\)\s*\{", "nested quantifier like (X+){2,}"),
    (r"\(\?:[^()]*[+*]\)[+*{]", "nested quantifier like (?:X+)+"),
    (r"[+*]\s*[+*{]", "stacked quantifiers like X** or X*+"),
    (r"\{[^{}]*\}\s*\{", "adjacent repetition counts like X{1}{2}"),
)


def validate_regex_safety(
    pattern: str, config: LibraryConfig = DEFAULT_CONFIG
) -> "re.Pattern":
    """Validate a user-supplied regex and return its compiled form.

    Raises :class:`InvalidPatternError` for empty/too-long patterns, compile
    errors, and heuristic catastrophic-backtracking constructs.
    """
    if not isinstance(pattern, str):
        raise InvalidPatternError(
            f"pattern must be a string, got {type(pattern).__name__}"
        )
    if not pattern.strip():
        raise InvalidPatternError("pattern must not be empty")
    if len(pattern) > config.max_pattern_length:
        raise InvalidPatternError(
            f"pattern too long ({len(pattern)} chars, max {config.max_pattern_length})"
        )
    for heuristic, reason in _DANGEROUS_PATTERN_HEURISTICS:
        if re.search(heuristic, pattern):
            raise InvalidPatternError(
                f"unsafe regex rejected ({reason}): {pattern!r}"
            )
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise InvalidPatternError(f"invalid regex {pattern!r}: {exc}") from None


@dataclass(frozen=True)
class PatternEntry:
    """A compiled detection pattern."""

    name: str
    pattern: str
    compiled: "re.Pattern"
    category: str
    severity: Severity
    builtin: bool
    description: str
    enabled: bool

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "pattern": self.pattern,
            "category": self.category,
            "severity": self.severity.name,
            "builtin": self.builtin,
            "description": self.description,
            "enabled": self.enabled,
        }


def _builtin_pattern_for(root: str) -> str:
    """Build a separator-tolerant pattern for a critical root.

    ``کص`` -> ``(?<!\\w)ک[^\\w]{0,2}ص(?!\\w)`` : tolerates up to two
    non-word characters between letters, anchored so ordinary words that
    merely *contain* the letters are not matched (those stay with the
    dictionary engine, which applies proper boundaries).
    """
    escaped = _SEPARATOR.join(re.escape(ch) for ch in root)
    return r"(?<!\w)" + escaped + r"(?!\w)"


class PatternEngine:
    """Registry + scanner for detection patterns."""

    def __init__(self, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self.config = config
        self._patterns: Dict[str, PatternEntry] = {}
        self.version: int = 0
        self._install_builtins()

    # -- registry -----------------------------------------------------------

    def _install_builtins(self) -> None:
        for root in DEFAULT_OBFUSCATION_ROOTS:
            name = f"builtin_obfuscation_{root}"
            pattern = _builtin_pattern_for(root)
            self._patterns[name] = PatternEntry(
                name=name,
                pattern=pattern,
                compiled=validate_regex_safety(pattern, self.config),
                category="obfuscation",
                severity=Severity.CRITICAL,
                builtin=True,
                description=(
                    f"separator-tolerant obfuscation pattern for the critical "
                    f"root {root!r}"
                ),
                enabled=True,
            )

    def add(
        self,
        name: str,
        pattern: str,
        category: str = "custom",
        severity: "Severity | str" = Severity.MEDIUM,
        description: str = "",
        enabled: bool = True,
    ) -> PatternEntry:
        if not isinstance(name, str) or not name.strip():
            raise InvalidPatternError("pattern name must be a non-empty string")
        name = name.strip()
        if name in self._patterns:
            raise DuplicateEntryError(
                f"pattern {name!r} already exists; remove it first"
            )
        if len(self._patterns) >= self.config.max_patterns:
            raise InvalidPatternError(
                f"pattern limit reached ({self.config.max_patterns}); "
                "remove one before adding another"
            )
        compiled = validate_regex_safety(pattern, self.config)
        try:
            severity_value = Severity.from_string(severity)
        except ValueError as exc:
            raise InvalidPatternError(str(exc)) from None
        entry = PatternEntry(
            name=name,
            pattern=pattern,
            compiled=compiled,
            category=category.strip() or "custom",
            severity=severity_value,
            builtin=False,
            description=description,
            enabled=enabled,
        )
        self._patterns[name] = entry
        self.version += 1
        return entry

    def remove(self, name: str) -> bool:
        existing = self._patterns.get(name)
        if existing is None:
            return False
        if existing.builtin:
            raise InvalidPatternError(
                f"built-in pattern {name!r} cannot be removed; disable it instead"
            )
        del self._patterns[name]
        self.version += 1
        return True

    def set_enabled(self, name: str, enabled: bool) -> bool:
        if name not in self._patterns:
            return False
        old = self._patterns[name]
        self._patterns[name] = PatternEntry(
            name=old.name,
            pattern=old.pattern,
            compiled=old.compiled,
            category=old.category,
            severity=old.severity,
            builtin=old.builtin,
            description=old.description,
            enabled=enabled,
        )
        self.version += 1
        return True

    def get(self, name: str) -> Optional[PatternEntry]:
        return self._patterns.get(name)

    def list_patterns(self) -> List[PatternEntry]:
        return list(self._patterns.values())

    # -- scanning -----------------------------------------------------------

    def scan(self, text: str) -> List[Tuple[int, int, PatternEntry, str]]:
        """Run all enabled patterns; returns (start, end, entry, matched)."""
        results: List[Tuple[int, int, PatternEntry, str]] = []
        budget = self.config.max_matches
        for entry in self._patterns.values():
            if not entry.enabled:
                continue
            for match in entry.compiled.finditer(text):
                if match.start() == match.end():
                    continue  # ignore zero-width matches
                results.append((match.start(), match.end(), entry, match.group(0)))
                if len(results) >= budget:
                    return results
        return results


__all__ = [
    "PatternEngine",
    "PatternEntry",
    "validate_regex_safety",
    "DEFAULT_OBFUSCATION_ROOTS",
]
