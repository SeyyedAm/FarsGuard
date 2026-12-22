"""Persian-specific data tables: clitics/suffixes and confusable letters.

These tables are used for word-boundary checking and fuzzy matching. They are
intentionally NOT part of text normalization: normalization never merges
similar-looking letters (that would turn ordinary words into offensive ones);
only the fuzzy detector uses confusable classes, and only when comparing a
token against candidate dictionary terms.
"""

from __future__ import annotations

#: Common Persian clitics/suffixes that may legally follow a dictionary term
#: in an EXACT (whole-word) match, e.g. "کس" + "کش" -> "کسکش".
#: Checked longest-first; the *entire* continuation after the term must be one
#: of these strings. English inflection suffixes are included so that English
#: entries ("fuck" -> "fucking") behave the same way.
ALLOWED_SUFFIXES_RAW = (
    "هایم", "هایت", "هایش", "های",
    "مان", "تان", "شان",
    "تون", "مون", "شون",
    "ها", "ام", "ات", "اش", "ای", "ون",
    "دم", "دت", "دش", "ده",
    "یم", "یت", "یش",
    "ing", "ers", "es", "ed", "er",
    "و", "ی", "م", "ت", "ش", "ک", "د", "ه",
    "s", "y", "z",
)

#: Longest-first ordering, computed once.
ALLOWED_SUFFIXES: tuple = tuple(
    sorted(set(ALLOWED_SUFFIXES_RAW), key=len, reverse=True)
)

#: Confusable letter classes used ONLY by the fuzzy detector when computing
#: edit distance: substituting a letter with another member of the same class
#: costs nothing (these are the classic Persian keyboard/eye typos).
#: Deliberately NOT merged: آ/ا (names and words differ), ک/گ, ج/ز, ی/و ...
CONFUSABLE_CLASSES: frozenset = frozenset(
    (
        frozenset("گقغ"),
        frozenset("سصث"),
        frozenset("تط"),
        frozenset("زذضظ"),
        frozenset("هح"),
    )
)


def substitution_cost(a: str, b: str) -> int:
    """Edit-distance substitution cost with confusable-class awareness."""
    if a == b:
        return 0
    for cls in CONFUSABLE_CLASSES:
        if a in cls and b in cls:
            return 0
    return 1


def is_same_class(a: str, b: str) -> bool:
    if a == b:
        return True
    for cls in CONFUSABLE_CLASSES:
        if a in cls and b in cls:
            return True
    return False
