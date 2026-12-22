"""FarsGuard detection components: dictionary, pattern, fuzzy, context and
the deterministic ensemble classifier."""

from .classifier import (
    LABEL_CLEAN,
    LABEL_OFFENSIVE,
    LABEL_SUSPICIOUS,
    EnsembleClassifier,
)
from .context import ContextAnalyzer, ContextAssessment, ContextLabel
from .dictionary import AhoCorasick, DictionaryCandidate, DictionaryDetector
from .fuzzy import FuzzyMatcher, delete_variants, edit_distance_bounded, similarity
from .pattern import PatternEngine, PatternEntry, validate_regex_safety

__all__ = [
    "AhoCorasick",
    "DictionaryCandidate",
    "DictionaryDetector",
    "FuzzyMatcher",
    "PatternEngine",
    "PatternEntry",
    "validate_regex_safety",
    "ContextAnalyzer",
    "ContextAssessment",
    "ContextLabel",
    "EnsembleClassifier",
    "LABEL_CLEAN",
    "LABEL_SUSPICIOUS",
    "LABEL_OFFENSIVE",
    "delete_variants",
    "edit_distance_bounded",
    "similarity",
]
