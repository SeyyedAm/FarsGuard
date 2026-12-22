"""In-memory lexicon storage and the wordlist management API.

- :class:`Lexicon` — CRUD over validated entries (used by the detector).
- :class:`WordlistManager` — import/export/validation on top of a Lexicon,
  with explicit (never silent) duplicate/overwrite handling.
- :func:`load_builtin_lexicon` — the curated lexicon bundled with the package.
"""

from __future__ import annotations

import json
import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ..config import LibraryConfig, DEFAULT_CONFIG, MatchMode, Severity
from ..exceptions import DuplicateEntryError, WordlistError
from ..normalization.unicode import ZWNJ
from . import loader
from .validator import validate_entry, validate_entries

# ---------------------------------------------------------------------------
# Entry model
# ---------------------------------------------------------------------------


def entry_key(term: str) -> str:
    """Canonical key for a term: ZWNJ removed and whitespace collapsed, so
    that "بی‌شرف" and "بی شرف" style variants can be reasoned about."""
    return " ".join(term.replace(ZWNJ, "").split())


def term_variants(term: str) -> Tuple[str, ...]:
    """Matching variants for a term.

    A term containing ZWNJ is indexed both without it ("بیشرف") and with it
    replaced by a space ("بی شرف"), because users type all three forms.
    The matching normalization removes ZWNJ from text, so the joined variant
    covers "بی‌شرف" and "بیشرف", the spaced variant covers "بی شرف".
    """
    if ZWNJ in term:
        return (term.replace(ZWNJ, ""), term.replace(ZWNJ, " "))
    return (term,)


@dataclass(frozen=True)
class Entry:
    """A single lexicon entry."""

    term: str
    category: str
    severity: Severity
    match_mode: MatchMode
    enabled: bool
    source: str

    @property
    def key(self) -> str:
        return entry_key(self.term)

    @property
    def variants(self) -> Tuple[str, ...]:
        return term_variants(self.term)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "category": self.category,
            "severity": self.severity.name,
            "match_mode": self.match_mode.name,
            "enabled": self.enabled,
            "source": self.source,
        }


def _entry_from_validated(data: Dict[str, Any]) -> Entry:
    return Entry(
        term=data["term"],
        category=data["category"],
        severity=data["severity"],
        match_mode=data["match_mode"],
        enabled=data["enabled"],
        source=data["source"],
    )


# ---------------------------------------------------------------------------
# Lexicon (CRUD storage)
# ---------------------------------------------------------------------------


class Lexicon:
    """Ordered storage of validated entries keyed by :func:`entry_key`."""

    def __init__(self) -> None:
        self._entries: Dict[str, Entry] = {}
        self.version: int = 0

    # -- CRUD ----------------------------------------------------------------

    def add(
        self,
        term: str,
        category: str = "custom",
        severity: "Severity | str" = Severity.MEDIUM,
        match_mode: "MatchMode | str" = MatchMode.EXACT,
        enabled: bool = True,
        source: str = "api",
        *,
        replace: bool = False,
    ) -> Entry:
        data = validate_entry(
            {
                "term": term,
                "category": category,
                "severity": severity,
                "match_mode": match_mode,
                "enabled": enabled,
            },
            source=source,
        )
        entry = _entry_from_validated(data)
        existing = self._entries.get(entry.key)
        if existing is not None and not replace:
            raise DuplicateEntryError(
                f"term {entry.term!r} (key {entry.key!r}) already exists; "
                "use replace=True or update() to change it"
            )
        self._entries[entry.key] = entry
        self.version += 1
        return entry

    def update(
        self,
        term: str,
        *,
        category: "str | None" = None,
        severity: "Severity | str | None" = None,
        match_mode: "MatchMode | str | None" = None,
        enabled: "bool | None" = None,
    ) -> Entry:
        key = entry_key(validate_term_key(term))
        entry = self._entries.get(key)
        if entry is None:
            raise WordlistError(f"term {term!r} not found in the lexicon")
        new_data = entry.to_dict()
        new_data["source"] = entry.source
        if category is not None:
            new_data["category"] = category
        if severity is not None:
            new_data["severity"] = severity
        if match_mode is not None:
            new_data["match_mode"] = match_mode
        if enabled is not None:
            new_data["enabled"] = enabled
        # re-validate through the full pipeline (the key cannot change since
        # the term itself is immutable here)
        validated = validate_entry(new_data, source=entry.source)
        replacement = _entry_from_validated(validated)
        self._entries[replacement.key] = replacement
        self.version += 1
        return replacement

    def remove(self, term: str) -> bool:
        key = entry_key(term)
        if key in self._entries:
            del self._entries[key]
            self.version += 1
            return True
        return False

    def set_severity(self, term: str, severity: "Severity | str") -> Entry:
        """Override the severity of a single term (developer override)."""
        return self.update(term, severity=severity)

    # -- queries -------------------------------------------------------------

    def get(self, term: str) -> Optional[Entry]:
        return self._entries.get(entry_key(term))

    def has(self, term: str) -> bool:
        return entry_key(term) in self._entries

    def terms(self) -> List[str]:
        return [e.term for e in self._entries.values()]

    def entries(self) -> List[Entry]:
        return list(self._entries.values())

    def enabled_entries(self) -> List[Entry]:
        return [e for e in self._entries.values() if e.enabled]

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[Entry]:
        return iter(self._entries.values())

    def summary(self) -> Dict[str, Any]:
        by_cat: Dict[str, int] = {}
        by_sev: Dict[str, int] = {}
        for e in self._entries.values():
            by_cat[e.category] = by_cat.get(e.category, 0) + 1
            by_sev[e.severity.name] = by_sev.get(e.severity.name, 0) + 1
        return {
            "total": len(self._entries),
            "enabled": len(self.enabled_entries()),
            "by_category": by_cat,
            "by_severity": by_sev,
        }


def validate_term_key(term: Any) -> str:
    """Validate a term used as a lookup key (non-empty string)."""
    if not isinstance(term, str) or not term.strip():
        raise WordlistError(f"term must be a non-empty string, got {term!r}")
    return term


# ---------------------------------------------------------------------------
# Wordlist manager (import / export / validation)
# ---------------------------------------------------------------------------


@dataclass
class ImportReport:
    """Result of a wordlist import."""

    file: str
    imported: int = 0
    skipped_duplicates: int = 0
    updated: int = 0
    warnings: List[str] = field(default_factory=list)

    def __str__(self) -> str:  # pragma: no cover - display helper
        return (
            f"ImportReport(file={self.file}, imported={self.imported}, "
            f"updated={self.updated}, skipped_duplicates={self.skipped_duplicates}, "
            f"warnings={len(self.warnings)})"
        )


class WordlistManager:
    """Import/export/validation of wordlists on top of a :class:`Lexicon`.

    Guarantees:

    * importing never silently overwrites conflicting entries (raises unless
      ``replace=True``);
    * in-file duplicates are reported, not silently deduplicated (unless
      ``dedupe=True``);
    * exporting never overwrites an existing file (raises unless
      ``overwrite=True``).
    """

    def __init__(self, lexicon: Lexicon, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self._lexicon = lexicon
        self.config = config

    @property
    def lexicon(self) -> Lexicon:
        return self._lexicon

    # -- import --------------------------------------------------------------

    def import_file(
        self,
        path: "str | Path",
        *,
        replace: bool = False,
        dedupe: bool = False,
    ) -> ImportReport:
        p = Path(path)
        raw_entries, warnings = loader.load_file(p)
        source = str(p)
        report = ImportReport(file=source, warnings=warnings)

        if not raw_entries:
            raise WordlistError(f"{source}: file contains no entries")

        dupes = loader.find_duplicate_keys(raw_entries)
        if dupes:
            listing = ", ".join(
                f"{key!r} -> {terms}" for key, terms in list(dupes.items())[:10]
            )
            if not dedupe:
                raise WordlistError(
                    f"{source}: duplicate terms detected: {listing}; "
                    "resolve them or pass dedupe=True to keep the first occurrence"
                )
            report.warnings.append(
                f"{source}: {sum(len(v) - 1 for v in dupes.values())} duplicate "
                "entries skipped (dedupe=True)"
            )

        validated = validate_entries(raw_entries, source=source)

        # de-duplicate within the file, keeping the first occurrence per key
        seen_keys: Dict[str, Dict[str, Any]] = {}
        for data in validated:
            key = entry_key(data["term"])
            if key in seen_keys:
                report.skipped_duplicates += 1
                continue
            seen_keys[key] = data

        # two-phase: plan first, then apply — a conflict aborts the whole
        # import without leaving a partially applied state
        plan_add: List[Entry] = []
        plan_update: List[Entry] = []
        conflicts: List[str] = []
        for data in seen_keys.values():
            entry = _entry_from_validated(data)
            existing = self._lexicon.get(entry.term)
            if existing is None:
                plan_add.append(entry)
            elif (
                existing.category == entry.category
                and existing.severity == entry.severity
                and existing.match_mode == entry.match_mode
                and existing.enabled == entry.enabled
            ):
                report.skipped_duplicates += 1  # identical, nothing to do
            elif replace:
                plan_update.append(entry)
            else:
                conflicts.append(
                    f"{entry.term!r}: existing "
                    f"(category={existing.category}, severity={existing.severity.name}) "
                    f"vs imported (category={entry.category}, "
                    f"severity={entry.severity.name})"
                )
        if conflicts:
            raise WordlistError(
                f"{source}: {len(conflicts)} entr"
                + ("y conflicts" if len(conflicts) == 1 else "ies conflict")
                + " with the existing lexicon:\n  "
                + "\n  ".join(conflicts[:10])
                + ("\n..." if len(conflicts) > 10 else "")
                + "\nPass replace=True to update existing entries."
            )

        for entry in plan_add:
            self._lexicon.add(
                entry.term,
                entry.category,
                entry.severity,
                entry.match_mode,
                entry.enabled,
                source=entry.source,
            )
            report.imported += 1
        for entry in plan_update:
            self._lexicon.update(
                entry.term,
                category=entry.category,
                severity=entry.severity,
                match_mode=entry.match_mode,
                enabled=entry.enabled,
            )
            report.updated += 1
        return report

    # -- export --------------------------------------------------------------

    def export_file(
        self,
        path: "str | Path",
        *,
        format: "str | None" = None,
        overwrite: bool = False,
    ) -> int:
        p = Path(path)
        fmt = (format or p.suffix or "").lower().lstrip(".")
        if fmt not in ("json", "csv", "tsv", "txt"):
            raise WordlistError(
                f"{p}: unsupported export format {fmt!r}; supported: json, csv, tsv, txt"
            )
        if p.exists() and not overwrite:
            raise WordlistError(
                f"{p}: file already exists; pass overwrite=True to replace it "
                "(exporting never overwrites silently)"
            )
        entries = self._lexicon.entries()
        if fmt == "json":
            payload = {
                "name": p.stem,
                "entries": [e.to_dict() for e in entries],
            }
            p.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        elif fmt in ("csv", "tsv"):
            delim = "\t" if fmt == "tsv" else ","
            with p.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh, delimiter=delim)
                writer.writerow(["term", "category", "severity", "match_mode", "enabled"])
                for e in entries:
                    writer.writerow(
                        [e.term, e.category, e.severity.name, e.match_mode.name, e.enabled]
                    )
        else:  # txt
            lines = [f"{e.term}\t{e.category}\t{e.severity.name}" for e in entries]
            p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(entries)

    # -- validation ----------------------------------------------------------

    def validate(self) -> List[str]:
        """Re-validate every stored entry; returns a list of problems
        (empty list means the lexicon is consistent)."""
        problems: List[str] = []
        keys = {}
        for entry in self._lexicon.entries():
            try:
                data = validate_entry(entry.to_dict(), source=entry.source)
            except WordlistError as exc:
                problems.append(str(exc))
                continue
            key = entry_key(data["term"])
            if key in keys:
                problems.append(
                    f"terms {keys[key]!r} and {entry.term!r} share the same key {key!r}"
                )
            else:
                keys[key] = entry.term
            # variant collision: joined variant of one equals another entry's key
            for variant in (
                term_variants(entry.term)[1:] if ZWNJ in entry.term else ()
            ):
                vkey = entry_key(variant)
                if vkey in keys and keys[vkey] != entry.term:
                    problems.append(
                        f"term {entry.term!r} variant {variant!r} collides with "
                        f"stored term {keys[vkey]!r}"
                    )
        return problems


# ---------------------------------------------------------------------------
# Built-in lexicon
# ---------------------------------------------------------------------------

BUILTIN_LEXICON_PATH = Path(__file__).parent / "data" / "builtin_lexicon.json"


def load_builtin_lexicon() -> List[Entry]:
    """Load the curated lexicon bundled with the package.

    Provenance: authored for FarsGuard (no external dataset was available
    offline; see docs/dataset_policy.md). Entries carry severity/category that
    developers may freely override.
    """
    try:
        raw = json.loads(BUILTIN_LEXICON_PATH.read_text(encoding="utf-8"))
    except OSError as exc:  # pragma: no cover - packaging error
        raise WordlistError(
            f"Cannot read built-in lexicon at {BUILTIN_LEXICON_PATH}: {exc}"
        ) from None
    except json.JSONDecodeError as exc:  # pragma: no cover - packaging error
        raise WordlistError(
            f"Built-in lexicon file is corrupted: {BUILTIN_LEXICON_PATH}: {exc}"
        ) from None
    entries_raw = raw.get("entries", [])
    validated = validate_entries(entries_raw, source="builtin_lexicon.json")
    return [_entry_from_validated({**v, "source": "builtin"}) for v in validated]


__all__ = [
    "Entry",
    "Lexicon",
    "WordlistManager",
    "ImportReport",
    "entry_key",
    "term_variants",
    "load_builtin_lexicon",
    "BUILTIN_LEXICON_PATH",
]
