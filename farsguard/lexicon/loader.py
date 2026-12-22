"""Loading wordlists from JSON / CSV / TSV / TXT files (UTF-8, BOM-tolerant).

Every loader raises :class:`farsguard.exceptions.WordlistError` with the file
path and, where possible, the offending line number. Never raises a bare
``KeyError``/``UnicodeDecodeError`` to the caller.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ..exceptions import WordlistError

JSON_FORMATS = {".json"}
CSV_FORMATS = {".csv", ".tsv"}
TXT_FORMATS = {".txt", ".list", ".words"}

#: Columns accepted in CSV headers.
_HEADER_FIELDS = {
    "term": "term",
    "word": "term",
    "category": "category",
    "severity": "severity",
    "match_mode": "match_mode",
    "matchmode": "match_mode",
    "mode": "match_mode",
    "enabled": "enabled",
}


def _open_text(path: Path):
    try:
        return path.open("r", encoding="utf-8-sig")
    except FileNotFoundError:
        raise WordlistError(f"Wordlist file not found: {path}") from None
    except IsADirectoryError:
        raise WordlistError(f"Expected a file, got a directory: {path}") from None
    except OSError as exc:
        raise WordlistError(f"Cannot open wordlist file {path}: {exc}") from None


def _read_all_text(path: Path) -> str:
    with _open_text(path) as fh:
        try:
            return fh.read()
        except UnicodeDecodeError as exc:
            raise WordlistError(
                f"{path}: file is not valid UTF-8 ({exc}); "
                "re-save the file with UTF-8 encoding"
            ) from None


def load_json_file(path: Path) -> List[Dict[str, Any]]:
    """Load entries from JSON.

    Accepted shapes:
      * ``[{"term": ..., "category": ..., ...}, ...]``
      * ``{"entries": [ ... ]}``
      * ``{"<term>": {"category": ...}, ...}`` (term -> properties;
        a ``null`` value means "use defaults")
    """
    raw = _read_all_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WordlistError(
            f"{path}: invalid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "entries" in data:
            entries = data["entries"]
            if not isinstance(entries, list):
                raise WordlistError(
                    f"{path}: 'entries' must be a list, got {type(entries).__name__}"
                )
            return entries
        converted: List[Dict[str, Any]] = []
        for term, props in data.items():
            if props is None:
                converted.append({"term": term})
            elif isinstance(props, dict):
                converted.append({"term": term, **props})
            else:
                raise WordlistError(
                    f"{path}: value for term {term!r} must be an object or null, "
                    f"got {type(props).__name__}"
                )
        return converted
    raise WordlistError(
        f"{path}: JSON must be a list of entries, an object with 'entries', "
        f"or a term->props mapping, got {type(data).__name__}"
    )


def load_csv_file(path: Path, delimiter: "str | None" = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Load entries from CSV/TSV.

    Supports an optional header row (detected by a ``term`` column). Without a
    header the columns are interpreted as ``term[,category[,severity[,match_mode]]]``.
    Returns ``(entries, warnings)``.
    """
    if delimiter is None:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    entries: List[Dict[str, Any]] = []
    warnings: List[str] = []
    columns: "List[str] | None" = None
    with _open_text(path) as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        for line_no, row in enumerate(reader, start=1):
            if not row or all(not c.strip() for c in row):
                continue
            if columns is None:
                candidate = [c.strip().lower() for c in row]
                if "term" in candidate:
                    columns = [_HEADER_FIELDS.get(c, "") for c in candidate]
                    if "term" not in columns:
                        raise WordlistError(f"{path}: header row lacks a 'term' column")
                    continue
                # no header: positional interpretation
                columns = ["term", "category", "severity", "match_mode", "enabled"]
            values = [c.strip() for c in row]
            if len(values) > len(columns):
                warnings.append(f"{path}: line {line_no} has {len(values)} columns, "
                                f"expected {len(columns)}; extra values ignored")
                values = values[: len(columns)]
            entry: Dict[str, Any] = {}
            for col, val in zip(columns, values):
                if col and val != "":
                    entry[col] = val
            if not entry:
                continue
            if "term" not in entry:
                warnings.append(f"{path}: line {line_no} has no term; skipped")
                continue
            entries.append(entry)
    if columns is None:
        raise WordlistError(f"{path}: file contains no data rows")
    return entries, warnings


def load_txt_file(path: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Load entries from a plain-text file, one term per line.

    Lines starting with ``#`` are comments. A line may optionally carry
    tab-separated metadata: ``term<TAB>category<TAB>severity``.
    """
    entries: List[Dict[str, Any]] = []
    warnings: List[str] = []
    raw = _read_all_text(path)
    for line_no, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = [p.strip() for p in stripped.split("\t") if p.strip() != ""]
        if len(parts) == 1:
            entries.append({"term": parts[0]})
        elif len(parts) in (2, 3):
            entry = {"term": parts[0], "category": parts[1]}
            if len(parts) == 3:
                entry["severity"] = parts[2]
            entries.append(entry)
        else:
            warnings.append(
                f"{path}: line {line_no} has {len(parts)} tab-separated fields, "
                "expected 1-3; skipped"
            )
    return entries, warnings


def load_file(path: "str | Path", format: "str | None" = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Load a wordlist file, dispatching on ``format`` or file extension."""
    p = Path(path)
    fmt = (format or p.suffix or "").lower()
    if fmt.startswith("."):
        fmt = fmt[1:]
    if fmt == "json" or (not format and p.suffix.lower() in JSON_FORMATS):
        return load_json_file(p), []
    if fmt in ("csv", "tsv") or (not format and p.suffix.lower() in CSV_FORMATS):
        return load_csv_file(p)
    if fmt in ("txt", "list", "words", "text") or (not format and p.suffix.lower() in TXT_FORMATS):
        return load_txt_file(p)
    raise WordlistError(
        f"{p}: unsupported wordlist format {fmt!r}; supported: .json, .csv, .tsv, .txt"
    )


def find_duplicate_keys(entries: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """Group raw entries by their normalized key (ZWNJ removed, whitespace
    collapsed); returns ``{key: [original terms...]}`` for keys seen more than
    once."""
    from .manager import entry_key

    seen: Dict[str, List[str]] = {}
    for e in entries:
        term = e.get("term") if isinstance(e, dict) else None
        if isinstance(term, str) and term.strip():
            seen.setdefault(entry_key(term), []).append(term)
    return {k: v for k, v in seen.items() if len(v) > 1}


__all__ = [
    "load_file",
    "load_json_file",
    "load_csv_file",
    "load_txt_file",
    "find_duplicate_keys",
]
