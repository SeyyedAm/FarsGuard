"""Controlled approximate (fuzzy) matching for Persian typing variations.

Design (documented, measured, conservative):

* **Indexing** — SymSpell-style deletion neighbourhood: every dictionary term
  is indexed under all strings reachable by deleting up to
  ``config.fuzzy_index_max_deletes`` characters. A token's delete-variants are
  looked up in that index, so candidate sets stay tiny and no token is ever
  compared against the whole dictionary.
* **Distance** — Levenshtein with a band and early abandon. Substituting a
  letter with another member of the same confusable class
  (:data:`~farsguard.normalization.persian.CONFUSABLE_CLASSES`, e.g. س/ص, ت/ط,
  ه/ح, ز/ذ/ض/ظ, گ/ق/غ) costs 0; every other substitution costs 1.
* **False-positive control** — only single-word terms of at least
  ``config.min_term_length_for_fuzzy`` characters are indexed; tokens shorter
  than the profile minimum are skipped; similarity must clear the profile
  threshold *and* the distance must be within the profile's length-based
  distance rules. Non-confusable single substitutions (e.g. "زنده" vs
  "جنده") are rejected by the confusable-aware cost function.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..config import DEFAULT_CONFIG, LibraryConfig, MatchMode
from ..lexicon.manager import Entry
from ..normalization.persian import substitution_cost
from ..normalization.unicode import is_letter_char


def delete_variants(word: str, max_deletes: int) -> Set[str]:
    """All strings reachable from ``word`` by deleting up to ``max_deletes``
    characters (including intermediate and the original)."""
    variants = {word}
    frontier = {word}
    for _ in range(max_deletes):
        nxt: Set[str] = set()
        for w in frontier:
            for i in range(len(w)):
                nxt.add(w[:i] + w[i + 1 :])
        nxt -= variants
        variants |= nxt
        frontier = nxt
    return variants


def edit_distance_bounded(a: str, b: str, max_d: int) -> int:
    """Levenshtein distance with confusable-class substitution costs.

    Returns a value > ``max_d`` (early abandon) if the distance exceeds the
    budget.
    """
    if abs(len(a) - len(b)) > max_d:
        return max_d + 1
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        ca = a[i - 1]
        cur = [i] + [0] * len(b)
        row_min = i
        for j in range(1, len(b) + 1):
            v = min(
                prev[j - 1] + substitution_cost(ca, b[j - 1]),  # substitution
                prev[j] + 1,                                     # deletion
                cur[j - 1] + 1,                                  # insertion
            )
            cur[j] = v
            if v < row_min:
                row_min = v
        if row_min > max_d:
            return max_d + 1
        prev = cur
    return prev[len(b)]


def similarity(distance: int, length: int) -> float:
    return 1.0 - (distance / length) if length else 0.0


class FuzzyMatcher:
    """Deletion-index approximate matcher over enabled dictionary terms."""

    def __init__(self, config: LibraryConfig = DEFAULT_CONFIG) -> None:
        self.config = config
        self._index: Dict[str, Set[str]] = {}
        self._terms: Dict[str, Entry] = {}
        self._max_deletes = config.fuzzy_index_max_deletes
        self.indexed_terms: int = 0

    # -- index ---------------------------------------------------------------

    def rebuild(self, entries: List[Entry]) -> None:
        """(Re)build the deletion index from enabled single-word entries."""
        self._index = {}
        self._terms = {}
        for entry in entries:
            if not entry.enabled:
                continue
            # fuzzy operates on single words only, in joined normalized form
            for variant in entry.variants:
                word = variant.strip()
                if " " in word:
                    continue  # multiword expressions stay with the dictionary
                if len(word) < self.config.min_term_length_for_fuzzy:
                    continue  # short terms are FP-prone; exact matching covers them
                if entry.match_mode is MatchMode.SUBSTRING:
                    continue
                if word in self._terms:
                    # keep the higher-severity entry for the same word form
                    if self._terms[word].severity >= entry.severity:
                        continue
                self._terms[word] = entry
        for word in self._terms:
            for variant in delete_variants(word, self._max_deletes):
                self._index.setdefault(variant, set()).add(word)
        self.indexed_terms = len(self._terms)

    # -- matching ------------------------------------------------------------

    def candidates(self, token: str) -> Set[str]:
        if not self._index:
            return set()
        found: Set[str] = set()
        for variant in delete_variants(token, self._max_deletes):
            hits = self._index.get(variant)
            if hits:
                found |= hits
        return found

    def best_match(
        self, token: str, profile
    ) -> "Optional[Tuple[str, Entry, float]]":
        """Best fuzzy match for ``token`` under the profile's thresholds.

        Returns ``(term, entry, similarity)`` or ``None``. Deletion variants
        are generated only up to the distance the profile allows for this
        token length, keeping the per-token cost small.
        """
        if not profile.fuzzy_enabled:
            return None
        if len(token) < profile.fuzzy_min_token_length:
            return None
        allowed_d = profile.fuzzy_max_distance(len(token))
        if allowed_d < 1:
            return None
        if not all(is_letter_char(ch) for ch in token):
            return None  # skip digits/underscore mixes
        needed = min(allowed_d, self._max_deletes)
        found: Set[str] = set()
        for variant in delete_variants(token, needed):
            hits = self._index.get(variant)
            if hits:
                found |= hits
        best: "Optional[Tuple[str, Entry, float]]" = None
        for term in found:
            entry = self._terms[term]
            d = edit_distance_bounded(token, term, allowed_d)
            if d > allowed_d:
                continue
            sim = similarity(d, max(len(token), len(term)))
            if sim < profile.fuzzy_min_similarity:
                continue
            if best is None or (sim, entry.severity, -len(term)) > (
                best[2],
                best[1].severity,
                -len(best[0]),
            ):
                best = (term, entry, sim)
        return best


__all__ = ["FuzzyMatcher", "delete_variants", "edit_distance_bounded", "similarity"]
