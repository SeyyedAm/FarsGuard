# FarsGuard Architecture

## Overview

FarsGuard is a single-package, dependency-free Python library. One
`FarsGuardEngine` instance owns all state (lexicon, detectors, profiles,
cache); the public `FarsGuard` facade wraps it. Analysis is a deterministic
pipeline over four independent detection components whose outputs are
merged, context-scored, and aggregated.

```
                    ┌────────────────────────────────────────────────┐
 text (str) ──────► │ analyzer.analyze(text, profile)                │
                    │                                                │
                    │ 1. TextNormalizer.normalize_pair               │
                    │      ├─ display form (ZWNJ kept)               │
                    │      └─ matching form (ZWNJ removed)  + offsets│
                    │ 2. DictionaryDetector.scan(matching)           │
                    │    DictionaryDetector.scan(stripped projection)│
                    │ 3. PatternEngine.scan(matching)   [profile]    │
                    │    RulesEngine.scan(matching)     [always]     │
                    │ 4. FuzzyMatcher.best_match(token) [profile]    │
                    │ 5. overlap resolution (linear sweep)           │
                    │ 6. ContextAnalyzer per match                   │
                    │ 7. scoring.score_match / score_result          │
                    │ 8. EnsembleClassifier label                    │
                    └────────────────────────────────────────────────┘
                                        │
                                 AnalysisResult
```

## Text representation and offsets

Every analysis maintains **two representations** of the input:

1. **Original** — never modified; returned as `result.original_text`.
2. **Normalized** — deterministic and matching-friendly. Each character of
   the normalized text remembers the index of the original character it came
   from (`NormalizedText.offsets`). A span detected in normalized space is
   mapped back with `span_to_original(start, end)`, which also swallows
   dropped characters (diacritics, ZWNJ, collapsed elongation) between the
   endpoints so highlights never cut a word in half.

Normalization steps (single NFKC pass, single character loop filling both
buffers): Arabic→Persian letter folding (ي→ی, ك→ک, أ/إ→ا, ؤ→و, ئ→ی, ة→ه),
Persian/Arabic digits→ASCII, punctuation folding (؟→? ،→, ...), diacritics
and tatweel removal, zero-width/bidi removal (ZWNJ kept only in the display
form), ASCII lower-casing, whitespace-run collapsing, and letter-elongation
collapsing (runs ≥ 3 identical letters → 1; runs of exactly 2 are preserved
because legitimate words contain doubled letters: «الله», «شش»).

Deliberate non-goals: normalization never merges similar-looking letters
(آ/ا, ک/گ, ...) — that is reserved for the fuzzy detector's confusable
classes, applied only when comparing a token against candidate terms, so
ordinary words never become offensive ones through normalization.

## Detection components

### Dictionary (`detection/dictionary.py`)

An Aho-Corasick automaton is built over all **term variants** (joined and
spaced forms of ZWNJ terms), so scanning cost is O(text length),
dictionary-size-independent. Candidates are then filtered by the entry's
match mode:

- `EXACT`: no word character immediately before; the contiguous continuation
  after the term must be empty, a non-word character, or exactly one common
  Persian/English clitic suffix (`ALLOWED_SUFFIXES`: ها, های, م, ت, ش, و, ی,
  ک, ده, کش-free compounds are separate entries, plus English s/es/ed/ing...).
- `STEM`: word-start only; any continuation (for roots whose inflections are
  all offensive, e.g. «گایید»→«گاییدمت»).
- `SUBSTRING`: no boundary checks (rarely used; opt-in).

A **second scan** runs the same automaton over the *separator-stripped
projection* of the matching text (non-word characters removed, spaces kept),
which catches punctuation-hidden obfuscation («ک.صفت») while the same
boundary logic still blocks embedded ordinary words («کسالت», «آکسیژن»,
«شکسته», «نمکسالم»). Spans are mapped back to matching space before scoring.

### Pattern (`detection/pattern.py`)

Built-in obfuscation patterns are generated for a narrow list of critical
roots: root characters joined by `(?:[^\w]|_){0,2}`, anchored with
`(?<!\w)` / `(?!\w)` so ordinary words containing the letters are untouched
(those stay with the dictionary's boundary logic). User patterns are
validated by `validate_regex_safety`: non-empty, ≤ `max_pattern_length`,
compile check, and heuristics rejecting nested/stacked quantifiers. All
scanning is match-capped. Python `re` cannot be given a hard timeout — this
limitation is documented rather than hidden.

### Fuzzy (`detection/fuzzy.py`)

SymSpell-style deletion index: each enabled single-word term of length ≥ 4
(`min_term_length_for_fuzzy`; short terms are FP-prone and stay with exact
matching) is indexed under all deletion variants up to
`fuzzy_index_max_deletes`. Lookup generates the token's deletion variants
**only up to the distance the active profile allows for that token length**,
collects candidate terms from the index (tiny sets), and verifies each with
a banded Levenshtein whose substitution cost is 0 inside
`CONFUSABLE_CLASSES` (س/ص/ث, ت/ط, ز/ذ/ض/ظ, ه/ح, گ/ق/غ). This is what
catches «هرومزاده» while rejecting «زنده» (non-confusable ج→ز at distance 1
from «جنده» fails the similarity bar at MEDIUM and the confusable-cost rule
at every profile).

### Context (`detection/context.py`)

For every match, a window before (and a smaller one after) is inspected:

1. open-quote pairing → `QUOTED`;
2. negation/prohibition markers (نگو, نکن, ممنوع, بدون فحش, ...) before or
   after → `NEGATED`;
3. strong educational markers (معنی, ترجمه, واژهنامه, نقل قول, ...) or two
   weak ones (درباره, یعنی, ...) → `EDUCATIONAL`; one weak marker only →
   `UNCERTAIN`;
4. otherwise `ABUSIVE` (the default; the analyzer does **not** claim to
   detect abuse — it merely found no relativizing signal).

Labels map to confidence multipliers from the active profile: contexts
*reduce confidence* rather than hiding matches, so STRICT still flags
quoted usage while MEDIUM does not.

### Classifier (`detection/classifier.py`)

A deterministic **rule ensemble** (not a statistical model — no dataset was
available to train or calibrate one, and none is claimed): aggregates
per-match confidences into `is_flagged`, overall severity and confidence,
and assigns the text label CLEAN / SUSPICIOUS / OFFENSIVE.

## Scoring (`core/scoring.py`)

- Method base confidence: EXACT 0.85, STEM 0.82, SUBSTRING 0.78, pattern
  0.80 (×1.10 obfuscation boost), rule 0.85, fuzzy `0.45 + 0.4·similarity`.
- Match confidence = base × profile context weight, clamped to [0, 1].
- Flagged = confidence ≥ profile threshold AND severity ≥ profile floor.
- Result confidence = highest flagged-match confidence + deterministic
  0.05 support boost per additional flagged match, capped at 0.99.
- Severity and confidence remain separate concepts throughout.

Overlap resolution keeps, per transitive-overlap group (linear sweep over
start-sorted spans), the highest-severity, longest, earliest candidate;
`max_matches` then caps the result deterministically (severity-first).

## State and caching

`FarsGuardEngine` versions the lexicon, pattern set and rule set; detector
indexes rebuild lazily on the next analysis after any mutation, and the LRU
result cache (keyed by text + profile + versions) is cleared. Analysis
results for texts ≤ 10,000 characters are memoized. Statistics counters are
maintained per engine.

## Batch (`batch/processor.py`)

Chunked iteration preserving input order; every item goes through
`_analyze_item_safe`, which converts any exception into an `AnalysisResult`
with an `error` field (flagged=False) so one bad item never crashes a batch.
`on_progress(batch_index, processed, total)` fires per chunk; aggregate
statistics (total/flagged/errors, severity/category/method histograms,
throughput) come from `utils/statistics.py`.

## Integrations (`integrations/`)

Pure functions over plain update dicts. `extract_text` reads
message/edited_message/channel_post text/caption; `decide` maps an
AnalysisResult to an ALLOW/REVIEW/BLOCK **recommendation** (failures →
REVIEW); `suggested_reply` returns optional warning text. Nothing is ever
deleted, banned or modified by the library.

## Error hierarchy (`exceptions.py`)

`FarsGuardError` base; `ConfigurationError`/`SensitivityError` for profiles
and config; `WordlistError`/`DuplicateEntryError` for entries and file IO;
`InvalidPatternError` for unsafe regexes. All are `ValueError` subclasses
where appropriate so callers can catch narrowly or broadly.
