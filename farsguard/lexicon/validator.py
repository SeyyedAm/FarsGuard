"""Validation of wordlist entries with precise, actionable error messages."""

from __future__ import annotations

from typing import Any, Dict, List

from ..config import MAX_CATEGORY_LENGTH, MAX_TERM_LENGTH
from ..exceptions import WordlistError

_VALID_ENABLED = {"true": True, "false": False, "1": True, "0": False,
                  "yes": True, "no": False, "y": True, "n": False}


def validate_term(term: Any) -> str:
    if not isinstance(term, str):
        raise WordlistError(f"term must be a string, got {type(term).__name__}")
    term = term.strip()
    if not term:
        raise WordlistError("term must not be empty")
    if len(term) > MAX_TERM_LENGTH:
        raise WordlistError(
            f"term is too long ({len(term)} chars, max {MAX_TERM_LENGTH}): {term[:40]!r}..."
        )
    for ch in term:
        if ord(ch) < 32 or ord(ch) == 127:
            raise WordlistError(
                f"term contains control character U+{ord(ch):04X}: {term!r}"
            )
    # collapse inner whitespace runs, keep ZWNJ
    term = " ".join(term.split())
    return term


def validate_category(category: Any) -> str:
    if category is None:
        return "custom"
    if not isinstance(category, str):
        raise WordlistError(f"category must be a string, got {type(category).__name__}")
    category = category.strip()
    if not category:
        raise WordlistError("category must not be empty (use 'custom')")
    if len(category) > MAX_CATEGORY_LENGTH:
        raise WordlistError(
            f"category too long ({len(category)} chars, max {MAX_CATEGORY_LENGTH})"
        )
    return category


def parse_enabled(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _VALID_ENABLED:
            return _VALID_ENABLED[key]
    raise WordlistError(
        f"enabled must be a boolean (or 'true'/'false'), got {value!r}"
    )


def validate_entry(entry: Any, source: str = "<unknown>") -> Dict[str, Any]:
    """Validate one raw entry dict and return its normalized form.

    Raises :class:`WordlistError` with a message that names the source and the
    offending field.
    """
    if not isinstance(entry, dict):
        raise WordlistError(
            f"{source}: entry must be a dict with a 'term' field, got {type(entry).__name__}"
        )
    prefix = f"{source}: "
    if "term" not in entry:
        raise WordlistError(prefix + "entry is missing the required 'term' field")
    term = validate_term(entry["term"])
    try:
        category = validate_category(entry.get("category"))
        from ..config import MatchMode, Severity

        severity = Severity.from_string(entry.get("severity", "MEDIUM"))
        match_mode = MatchMode.from_string(entry.get("match_mode", "EXACT"))
        enabled = parse_enabled(entry.get("enabled"))
    except ValueError as exc:
        raise WordlistError(prefix + str(exc)) from None
    except TypeError as exc:
        raise WordlistError(prefix + str(exc)) from None
    return {
        "term": term,
        "category": category,
        "severity": severity,
        "match_mode": match_mode,
        "enabled": enabled,
        "source": source,
    }


def validate_entries(entries: List[Any], source: str = "<unknown>") -> List[Dict[str, Any]]:
    """Validate a list of entries, aggregating *all* errors into one message."""
    normalized: List[Dict[str, Any]] = []
    errors: List[str] = []
    for i, entry in enumerate(entries):
        try:
            normalized.append(validate_entry(entry, source=source))
        except WordlistError as exc:
            errors.append(f"  entry #{i + 1}: {exc}")
    if errors:
        raise WordlistError(
            f"{source}: {len(errors)} invalid entr"
            + ("y:\n" if len(errors) == 1 else "ies:\n")
            + "\n".join(errors)
        )
    return normalized


__all__ = [
    "validate_entry",
    "validate_entries",
    "validate_term",
    "validate_category",
    "parse_enabled",
]
