"""Custom moderation rules engine.

Rules are named regexes with category/severity metadata, applied on the
normalized text on every analysis (independently of the sensitivity profile's
pattern switch — they are explicit developer configuration). All regex safety
validation from the pattern module is reused.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..config import LibraryConfig, DEFAULT_CONFIG, Severity
from ..detection.pattern import validate_regex_safety
from ..exceptions import DuplicateEntryError, InvalidPatternError
from .models import ModerationRule


class RulesEngine:
    """Registry + scanner for named custom moderation rules."""

    def __init__(self, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self.config = config
        self._rules: Dict[str, ModerationRule] = {}
        self.version: int = 0

    # -- registry -------------------------------------------------------------

    def add_rule(
        self,
        name: str,
        pattern: str,
        category: str = "custom",
        severity: "Severity | str" = Severity.MEDIUM,
        description: str = "",
        enabled: bool = True,
    ) -> ModerationRule:
        if not isinstance(name, str) or not name.strip():
            raise InvalidPatternError("rule name must be a non-empty string")
        name = name.strip()
        if name in self._rules:
            raise DuplicateEntryError(f"rule {name!r} already exists; remove it first")
        if len(self._rules) >= self.config.max_patterns:
            raise InvalidPatternError(
                f"rule limit reached ({self.config.max_patterns}); "
                "remove one before adding another"
            )
        compiled = validate_regex_safety(pattern, self.config)
        try:
            severity_value = Severity.from_string(severity)
        except ValueError as exc:
            raise InvalidPatternError(str(exc)) from None
        rule = ModerationRule(
            name=name,
            pattern=pattern,
            compiled=compiled,
            category=category.strip() or "custom",
            severity=severity_value,
            enabled=enabled,
            description=description,
        )
        self._rules[name] = rule
        self.version += 1
        return rule

    def remove_rule(self, name: str) -> bool:
        if name in self._rules:
            del self._rules[name]
            self.version += 1
            return True
        return False

    def set_enabled(self, name: str, enabled: bool) -> bool:
        rule = self._rules.get(name)
        if rule is None:
            return False
        self._rules[name] = ModerationRule(
            name=rule.name,
            pattern=rule.pattern,
            compiled=rule.compiled,
            category=rule.category,
            severity=rule.severity,
            enabled=enabled,
            description=rule.description,
        )
        self.version += 1
        return True

    def get(self, name: str) -> Optional[ModerationRule]:
        return self._rules.get(name)

    def list_rules(self) -> List[ModerationRule]:
        return list(self._rules.values())

    # -- scanning -------------------------------------------------------------

    def scan(self, text: str) -> List[Tuple[int, int, ModerationRule, str]]:
        results: List[Tuple[int, int, ModerationRule, str]] = []
        budget = self.config.max_matches
        for rule in self._rules.values():
            if not rule.enabled:
                continue
            for match in rule.compiled.finditer(text):
                if match.start() == match.end():
                    continue
                results.append((match.start(), match.end(), rule, match.group(0)))
                if len(results) >= budget:
                    return results
        return results


__all__ = ["RulesEngine", "ModerationRule"]
