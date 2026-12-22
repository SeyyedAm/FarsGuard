"""FarsGuard normalization: deterministic Persian/Arabic-script text
normalization with original-offset preservation."""

from .text import NormalizedText, TextNormalizer
from .unicode import is_word_char, unicode_normalize

__all__ = [
    "NormalizedText",
    "TextNormalizer",
    "is_word_char",
    "unicode_normalize",
]
