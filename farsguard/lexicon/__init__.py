"""FarsGuard lexicon: entry storage, validation, loading and wordlist IO."""

from .manager import (
    BUILTIN_LEXICON_PATH,
    Entry,
    ImportReport,
    Lexicon,
    WordlistManager,
    entry_key,
    load_builtin_lexicon,
    term_variants,
)
from .validator import validate_entry, validate_entries

__all__ = [
    "BUILTIN_LEXICON_PATH",
    "Entry",
    "ImportReport",
    "Lexicon",
    "WordlistManager",
    "entry_key",
    "load_builtin_lexicon",
    "term_variants",
    "validate_entry",
    "validate_entries",
]
