# FarsGuard Usage Guide

A practical, example-driven companion to the [README](../README.md). Every
snippet runs as-is against the package (add the repository root to
`PYTHONPATH` if you did not install it).

## 1. Analyzing text

```python
from farsguard import FarsGuard

guard = FarsGuard()                     # MEDIUM profile by default

result = guard.analyze("این بی‌شرف دروغ گفت")

result.original_text            # the input, untouched
result.normalized_text          # display normalization (ZWNJ kept)
result.normalized_for_matching  # matching normalization (ZWNJ removed)
result.is_flagged               # True
result.severity.name            # 'HIGH'
result.confidence               # 0.9  (deterministic score, NOT a probability)
result.profile_name             # 'MEDIUM'
result.label                    # 'OFFENSIVE' (CLEAN/SUSPICIOUS/OFFENSIVE)

for m in result.matches:
    print(m.matched_text, m.start, m.end)   # slice of the ORIGINAL text
    print(m.term, m.category, m.severity.name, m.method, m.context_label)
    print(m.explanation)                    # human-readable justification
```

Convenience forms:

```python
guard.check(text)     # bool
guard.scan(text)      # list[Match]
guard.filter(text)    # flagged matches masked with '*'; length preserved
result.to_dict()      # plain dict
result.to_json()      # JSON string (ensure_ascii=False)
```

### What the fields mean

- **severity** — the configured classification (NONE..CRITICAL) of the
  matched term; the result severity is the maximum among flagged matches.
- **confidence** — deterministic 0..1 score for *this* match (method base ×
  context weight, plus a small support boost for multiple matches). Not a
  calibrated probability.
- **context_label** — how the term is used locally: `ABUSIVE` (no
  relativizing signal found), `QUOTED`, `EDUCATIONAL`, `NEGATED`,
  `UNCERTAIN`. Quoting/educational/negated contexts *reduce confidence*
  instead of removing the match.
- **warnings** — e.g. inputs longer than `max_text_length` (default
  200,000 chars) are truncated with a warning; the remainder is not scanned.

## 2. Sensitivity profiles

```python
guard.set_sensitivity("STRICT")      # LOW / MEDIUM / HIGH / STRICT
guard.sensitivity                    # 'STRICT'
```

Behaviour differences on the same four messages:

| Message | LOW | MEDIUM | HIGH | STRICT |
| --- | --- | --- | --- | --- |
| «تو احمق هستی» (LOW-severity insult) | – | ✓ | ✓ | ✓ |
| «تو حرومزاده هستی» (HIGH-severity) | ✓ | ✓ | ✓ | ✓ |
| «او گفت «احمق» و خندید» (quoted) | – | – | – | ✓ |
| «این ک ص فت رو دیدی؟» (obfuscated) | – | ✓ | ✓ | ✓ |
| «تو هرومزاده هستی» (1-letter typo) | – | ✓ | ✓ | ✓ |

Custom profiles:

```python
from farsguard import SensitivityProfile

guard.register_profile(SensitivityProfile(
    name="KIDS_CHANNEL",
    description="children channel: catch even quoted abuse",
    flag_confidence_threshold=0.5,
    min_severity="LOW",
    fuzzy_enabled=True,
    fuzzy_min_similarity=0.8,
    fuzzy_distance_rules=((5, 1), (8, 2)),
    patterns_enabled=True,
    context_weights={"QUOTED": 0.9, "EDUCATIONAL": 0.9, "NEGATED": 0.9},
))
guard.set_sensitivity("KIDS_CHANNEL")
```

To disable context relativization entirely (flag every match regardless of
quoting), set `require_context_check=False`.

## 3. Custom words and wordlists

```python
guard.add_word(term="فروش قلابی", category="scam", severity="HIGH")
guard.add_word(term="خطرناک", category="custom", severity="MEDIUM",
               match_mode="EXACT")          # EXACT | STEM | SUBSTRING
guard.set_word_severity("احمق", "CRITICAL")  # per-term override
guard.update_word("احمق", enabled=False)
guard.remove_word("فروش قلابی")
```

Loading files (JSON / CSV / TSV / TXT, UTF-8):

```python
report = guard.load_wordlist("community_words.json")
print(report.imported, report.skipped_duplicates, report.warnings)

guard.export_wordlist("backup.csv", format="csv")   # refuses to overwrite
guard.export_wordlist("backup.csv", overwrite=True)
problems = guard.validate_wordlist()                # [] when consistent
```

Duplicate/conflict policy (never silent):

- duplicate terms *inside* a file → `WordlistError` listing them, or pass
  `dedupe=True` to keep the first occurrence;
- entries conflicting with the existing lexicon → `WordlistError` listing
  every conflict, or pass `replace=True` to update in place;
- identical re-imports are idempotent (reported as skipped).

Errors are precise; e.g. an entry with `severity: "SUPER_BAD"` raises
`farsguard.exceptions.WordlistError: ... Unknown severity 'SUPER_BAD'...`.

## 4. Patterns and rules

```python
# obfuscation-style regex (validated for safety first)
guard.add_pattern("no_phone_spam", r"\b09\d{2}[\s.-]?\d{7}\b",
                  category="spam", severity="MEDIUM")

# named rule: always applied, independent of profile pattern switch
guard.add_rule("block_links", r"https?://\S+",
               category="spam", severity="HIGH", description="no links in #general")
```

Safety rails: length cap (default 300 chars), compile validation, rejection
of nested/stacked quantifiers (e.g. `(a+)+`, `a**`), zero-width matches
ignored, per-text match cap (default 200). Invalid input raises
`InvalidPatternError` with the reason.

## 5. Batch processing

```python
from farsguard import FarsGuard

guard = FarsGuard()

messages = [...]  # anything iterable, any size

def on_progress(batch_index, processed, total):
    print(f"{processed}/{total if total else '?'}")

results = guard.analyze_many(messages, batch_size=200, on_progress=on_progress)
assert len(results) == len(messages)            # order preserved
for r in results:
    if r.error:
        print("failed item:", r.error)          # one bad item ≠ failed batch
```

Aggregate statistics and streaming over huge inputs:

```python
from farsguard.batch.processor import BatchProcessor

report = BatchProcessor(guard).process(messages, batch_size=200)
report.stats        # total/flagged/errors, by_severity/category/method, throughput
report.flagged_count
```

## 6. Integrations (Bale / Telegram)

```python
from farsguard import FarsGuard
from farsguard.integrations import bale      # or: from farsguard.integrations import telegram as tg

guard = FarsGuard()

def handle_update(update: dict):
    text = bale.extract_text(update)          # None for photos/stickers/...
    if text is None:
        return                                 # nothing to moderate
    decision = bale.decide(guard.analyze(text),
                           block_at="HIGH", review_at="MEDIUM")
    if decision.should_review:
        # YOUR policy here — FarsGuard never deletes/bans/modifies anything
        print(decision.action.value, decision.reasons)
```

`decide()` thresholds are yours to configure; analysis failures map to
`REVIEW` rather than silently allowing content.

## 7. Configuration

```python
from farsguard import FarsGuard, LibraryConfig

config = LibraryConfig(
    max_text_length=100_000,    # inputs beyond this are truncated (with warning)
    max_matches=200,            # per-text match cap
    cache_size=2048,            # analysis-result LRU size
    enable_cache=True,          # memoize identical short inputs
    min_term_length_for_fuzzy=4 # shorter terms are exact-only (FP control)
)
guard = FarsGuard(config=config)
guard_no_cache = FarsGuard(enable_cache=False)
guard_no_builtin = FarsGuard(load_builtin_lexicon=False)  # start empty
```

## 8. Statistics and introspection

```python
guard.get_statistics()   # texts_analyzed, texts_flagged, matches_found,
                         # cache_hits/misses, total_elapsed_ms
guard.reset_statistics()
guard.describe()         # lexicon summary, automaton size, fuzzy index size,
                         # pattern/rule counts, profile names, cache stats
```

## 9. Testing your own configuration

```python
# quick sanity check of a wordlist change
guard.load_wordlist("new_terms.json", replace=True)
assert guard.check("جمله آزمایشی با واژه جدید") is True
assert guard.check("جمله معمولی") is False
```

For measurable behaviour, reuse the project's own harness: put your labeled
data in JSONL (`{"text": ..., "label": 0|1}` — see `datasets/schema.json`)
and run `python benchmarks/evaluate_accuracy.py` after pointing it at your
file.
