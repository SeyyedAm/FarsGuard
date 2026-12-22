"""Exception hierarchy for FarsGuard.

Every error raised intentionally by the library derives from
:class:`FarsGuardError`, so callers can catch a single base class.
"""

from __future__ import annotations


class FarsGuardError(Exception):
    """Base class for all errors raised by FarsGuard."""


class ConfigurationError(FarsGuardError, ValueError):
    """Raised when an invalid configuration or profile is supplied."""


class SensitivityError(ConfigurationError):
    """Raised for unknown or invalid sensitivity profiles."""


class WordlistError(FarsGuardError, ValueError):
    """Raised for invalid wordlists, entries, or import/export problems."""


class DuplicateEntryError(WordlistError):
    """Raised when an operation would silently overwrite or duplicate entries."""


class InvalidPatternError(FarsGuardError, ValueError):
    """Raised when a user regex is invalid or unsafe (compile error,
    pathological nesting, or excessive length)."""
