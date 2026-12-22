"""Dictionary-based detection using an Aho-Corasick automaton.

The automaton scans the normalized text once for ALL indexed term variants
(joined + spaced forms), so lookup cost is O(text length), independent of
dictionary size. Word-boundary behaviour is applied after the automaton
yields a candidate, per the entry's match mode:

* ``EXACT`` — character before must be a non-word character, and the text
  after the term must end the word (empty, a non-word character, or exactly
  one common clitic/suffix such as ``"ها"``, ``"م"``, ``"ing"``).
* ``STEM`` — same "before" rule, but any continuation is accepted (for roots
  whose inflections are all offensive, e.g. ``"گایید"`` -> ``"گاییدم"``).
* ``SUBSTRING`` — no boundary checks (opt-in for very short stems).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

from ..lexicon.manager import Entry
from ..normalization.persian import ALLOWED_SUFFIXES
from ..normalization.unicode import is_word_char


@dataclass(frozen=True)
class DictionaryCandidate:
    """A raw dictionary hit in *normalized* space (before offset mapping)."""

    start: int
    end: int
    entry: Entry
    variant: str


class AhoCorasick:
    """Minimal, dependency-free Aho-Corasick automaton over a set of terms."""

    __slots__ = ("children", "fail", "output", "terms", "node_count")

    def __init__(self, terms: Iterable[str]) -> None:
        self.children: List[Dict[str, int]] = [{}]
        self.fail: List[int] = [0]
        self.output: List[List[int]] = [[]]
        self.terms: List[str] = []
        seen = set()
        for term in terms:
            if not term or term in seen:
                continue
            seen.add(term)
            self.terms.append(term)
            node = 0
            for ch in term:
                nxt = self.children[node].get(ch)
                if nxt is None:
                    self.children.append({})
                    self.fail.append(0)
                    self.output.append([])
                    nxt = len(self.children) - 1
                    self.children[node][ch] = nxt
                node = nxt
            self.output[node].append(tid := len(self.terms) - 1)
        self._build_fail_links()
        self.node_count = len(self.children)

    def _build_fail_links(self) -> None:
        queue: List[int] = []
        for child in self.children[0].values():
            self.fail[child] = 0
            queue.append(child)
        head = 0
        while head < len(queue):
            node = queue[head]
            head += 1
            for ch, child in self.children[node].items():
                f = self.fail[node]
                while f != 0 and ch not in self.children[f]:
                    f = self.fail[f]
                target = self.children[f].get(ch, 0)
                self.fail[child] = 0 if target == child else target
                self.output[child] = self.output[child] + self.output[self.fail[child]]
                queue.append(child)

    def scan(self, text: str) -> "Iterator[Tuple[int, int, str]]":
        """Yield ``(start, end, term)`` for every occurrence of every term."""
        children, fail, output, terms = self.children, self.fail, self.output, self.terms
        state = 0
        for i, ch in enumerate(text):
            while True:
                nxt = children[state].get(ch)
                if nxt is not None:
                    state = nxt
                    break
                if state == 0:
                    break
                state = fail[state]
            outputs = output[state]
            if outputs:
                for tid in outputs:
                    term = terms[tid]
                    yield (i - len(term) + 1, i + 1, term)


def _is_whole_word(text: str, start: int, end: int, mode) -> bool:
    """Boundary check per :class:`~farsguard.config.MatchMode`."""
    from ..config import MatchMode

    if mode is MatchMode.SUBSTRING:
        return True
    if start > 0 and is_word_char(text[start - 1]):
        return False  # embedded inside a longer word
    if mode is MatchMode.STEM:
        return True
    # EXACT: the contiguous word continuation after the term must close the
    # word: either nothing, a non-word character, or exactly one common
    # clitic/suffix ("احمقی" -> "ی", "کسکش" needs the compound entry instead).
    n = len(text)
    if end >= n:
        return True
    if not is_word_char(text[end]):
        return True  # phrase continues after a space/punctuation
    j = end
    while j < n and is_word_char(text[j]):
        j += 1
    continuation = text[end:j]
    return continuation in ALLOWED_SUFFIXES


class DictionaryDetector:
    """Index-enabled exact/phrase detection over a :class:`Lexicon`."""

    def __init__(self) -> None:
        self._entries_by_variant: Dict[str, List[Entry]] = {}
        self._automaton: "AhoCorasick | None" = None
        self.node_count: int = 0
        self.term_count: int = 0

    def rebuild(self, entries: List[Entry]) -> None:
        """(Re)build the automaton from enabled entries."""
        self._entries_by_variant = {}
        variants: List[str] = []
        for entry in entries:
            if not entry.enabled:
                continue
            for variant in entry.variants:
                bucket = self._entries_by_variant.setdefault(variant, [])
                if entry not in bucket:
                    bucket.append(entry)
                if variant not in variants:
                    variants.append(variant)
        self._automaton = AhoCorasick(variants)
        self.node_count = self._automaton.node_count
        self.term_count = len(self._automaton.terms)

    def scan(self, text: str) -> List[DictionaryCandidate]:
        """Scan normalized text; returns boundary-filtered candidates."""
        if self._automaton is None:
            return []
        candidates: List[DictionaryCandidate] = []
        for start, end, variant in self._automaton.scan(text):
            for entry in self._entries_by_variant[variant]:
                if _is_whole_word(text, start, end, entry.match_mode):
                    candidates.append(
                        DictionaryCandidate(start, end, entry, variant)
                    )
        return candidates

    def stats(self) -> Dict[str, int]:
        return {
            "indexed_variants": self.term_count,
            "automaton_nodes": self.node_count,
        }


__all__ = ["AhoCorasick", "DictionaryCandidate", "DictionaryDetector"]
