# FarsGuard

**Advanced, offline-first Persian text moderation and offensive-language
detection library.**

FarsGuard helps Python developers detect potentially offensive, abusive,
insulting, discriminatory and inappropriate content in Persian text — chat
messages, social-media posts, forum comments — including informal writing,
Arabic-script variants, deliberate obfuscation and Persian/English mixed
language. It is pure standard-library Python: **no runtime dependencies, no
network access, no native extensions**.

> ⚠️ **Honesty first.** FarsGuard is a *configurable moderation tool*, not an
> oracle. It reports what its configured lexicon, patterns and heuristics
> matched, with a per-match explanation — and its documentation states its
> limitations plainly. It does not claim to measure anyone's intent, and it
> ships no third-party dataset (see [Limitations](#limitations)).

```python
from farsguard import FarsGuard

guard = FarsGuard()

result = guard.analyze("این بی‌شرف دروغ گفت")
print(result.is_flagged)      # True
print(result.severity)        # Severity.HIGH
print(result.matches[0].term) # بی‌شرف
print(result.matches[0].start, result.matches[0].end)  # offsets in ORIGINAL text
```

---

## Features

- **Deterministic Persian normalization** — Arabic/Persian letter folding
  (ي→ی, ك→ک), hamza/ta-marbuta handling, Persian & Arabic digits, Arabic
  diacritics, tatweel, ZWNJ and zero-width/bidi characters, letter
  elongation («سلاممممم»), whitespace and punctuation normalization — with
  **full preservation of the original text and character offsets**.
- **Dictionary detection** over an Aho-Corasick automaton: whole-word,
  phrase and root (STEM) matching, Persian clitic suffixes
  («ننتو», «احمق‌ها»), joined/spaced/ZWNJ spelling variants
  («بیشرف»/«بی‌شرف»/«بی شرف»), plus a separator-stripped second scan that
  catches punctuation-hidden obfuscation («ک.صفت») while ordinary embedded
  words («کسالت», «آکسیژن», «شکسته») stay clean.
- **Pattern detection** — a small built-in set of separator-tolerant
  obfuscation patterns for critical roots («ک ص», «ک-ص», «ک_ص») and
  user-supplied regexes with safety validation (length caps, compile checks,
  catastrophic-backtracking heuristics, match caps).
- **Controlled fuzzy detection** — SymSpell-style deletion index +
  confusable-class-aware bounded Levenshtein; catches «هرومزاده» (ح→ه typo)
  and «حروممزاده» without flagging «زنده» or «کسالت».
- **Context analysis** — quoted («او گفت «احمق»»), educational («معنی ...
  چیست؟»), negated («لعنت نگو») and direct usage are scored differently;
  contexts *reduce confidence* instead of silently hiding matches.
- **Severity system** — NONE / LOW / MEDIUM / HIGH / CRITICAL per term and
  per rule, with per-term developer overrides.
- **Sensitivity profiles** — LOW, MEDIUM, HIGH, STRICT plus custom profiles.
- **Custom wordlists** — Python lists, JSON, CSV, TSV and TXT (UTF-8, BOM
  tolerated), with metadata per entry, validation, duplicate detection and
  explicit (never silent) conflict handling on import/export.
- **Structured results** — original + normalized text, is_flagged, overall
  severity, confidence, per-match offsets/categories/methods/explanations.
- **Batch processing** — order-preserving, per-item error isolation,
  progress callbacks, aggregate statistics.
- **Integrations** — dependency-free Bale and Telegram helpers that only
  analyze and recommend; they never delete, ban or modify anything.
- **Reproducible benchmarks and evaluation harness** included.

---

## Installation

FarsGuard is not yet published to PyPI. From a checkout of this repository:

```bash
# from the repository root
pip install .            # runtime (no dependencies will be pulled)
pip install .[dev]       # + pytest for running the test suite
```

Or simply add the repository folder to `PYTHONPATH` / vendor the `farsguard`
package — it is self-contained. Requires Python **3.9+** (developed and
tested on CPython 3.12).

---

## Quick start

```python
from farsguard import FarsGuard, Severity

guard = FarsGuard()                     # MEDIUM sensitivity, builtin lexicon

guard.check("سلام خوبی؟")               # False
guard.check("تو احمق هستی")             # True

result = guard.analyze("این ک ص فت رو دیدی؟")   # separator obfuscation
print(result.severity)                  # Severity.CRITICAL
for m in result.matches:
    print(m.method, m.term, m.matched_text, m.start, m.end, m.confidence)

print(guard.filter("تو احمق هستی"))     # 'تو **** هستی'
print(guard.scan("حرومزاده اینجا"))     # [Match(term='حرومزاده', ...)]

for r in guard.analyze_many(["سلام", "احمق"]):   # batch, order preserved
    print(r.is_flagged, r.severity.name)
```

---

## API reference

All functionality is exposed through the `FarsGuard` facade. Everything is
synchronous and offline.

### Analysis

| Method | Returns | Description |
| --- | --- | --- |
| `analyze(text)` | `AnalysisResult` | Full analysis: both text forms, decision, matches with offsets, explanations, warnings. Raises `TypeError` for non-`str`. |
| `check(text)` | `bool` | `True` when the text is flagged under the active profile. |
| `scan(text)` | `list[Match]` | Detected matches only, anchored to the original text. |
| `filter(text, replacement="*")` | `str` | Masks **flagged** matches, preserving length and offsets. |
| `analyze_many(texts, batch_size=None, on_progress=None)` | `list[AnalysisResult]` | Batch analysis; order preserved; per-item failures captured in `result.error` instead of raising. |

`AnalysisResult` fields: `original_text`, `normalized_text` (display form,
ZWNJ kept), `normalized_for_matching`, `is_flagged`, `severity`,
`confidence`, `profile_name`, `matches`, `categories`, `detection_methods`,
`explanations`, `warnings`, `elapsed_ms`, `label` (CLEAN / SUSPICIOUS /
OFFENSIVE), `error`, plus `to_dict()` / `to_json()`.

`Match` fields: `term`, `matched_text` (original slice), `category`,
`severity`, `method` (`dictionary`/`pattern`/`fuzzy`/`rule`), `start`/`end`
(**offsets into the original input**), `normalized_start`/`normalized_end`,
`normalized_match`, `confidence`, `flagged`, `context_label`,
`context_signals`, `explanation`, `detection_detail`.

**Confidence and severity are separate concepts**: severity is the
configured classification of a term; confidence is a deterministic 0–1 score
for the specific match (method base × context weight). A match is flagged
when its confidence reaches the profile threshold **and** its severity meets
the profile floor. Confidence is not a calibrated probability.

### Words and wordlists

| Method | Description |
| --- | --- |
| `add_word(term, category="custom", severity="MEDIUM", match_mode="EXACT", enabled=True)` | Add an entry (raises `DuplicateEntryError` on duplicates). |
| `remove_word(term)` / `update_word(term, **fields)` / `set_word_severity(term, severity)` | CRUD and per-term severity override. |
| `list_words()` | Entries as dicts. |
| `load_wordlist(path, replace=False, dedupe=False)` | Import JSON / CSV / TSV / TXT (UTF-8). In-file duplicates raise unless `dedupe=True`; conflicting entries raise unless `replace=True`. Returns an `ImportReport`. |
| `export_wordlist(path, overwrite=False, format=None)` | Export; never overwrites an existing file unless asked. |
| `validate_wordlist()` | Re-validate all entries; returns a list of problems. |

Entry metadata: `term`, `category`, `severity` (NONE..CRITICAL),
`match_mode` (`EXACT` whole word with clitic suffixes / `STEM` word-start
plus any continuation / `SUBSTRING` raw match), `enabled`.

### Sensitivity

| Method | Description |
| --- | --- |
| `set_sensitivity("LOW"|"MEDIUM"|"HIGH"|"STRICT"|profile|dict)` | Switch the active profile. |
| `register_profile(SensitivityProfile(...) or dict, replace=False)` | Register a custom profile. |
| `sensitivity` / `list_profiles()` | Current profile name / available names. |

Profile knobs: `flag_confidence_threshold`, `min_severity`, `fuzzy_enabled`,
`fuzzy_min_similarity`, `fuzzy_distance_rules` (length→distance),
`fuzzy_min_token_length`, `patterns_enabled`, `context_weights`
(QUOTED / EDUCATIONAL / NEGATED multipliers), `require_context_check`.

### Patterns and rules

```python
guard.add_pattern("links", r"https?://\S+", category="spam", severity="HIGH")
guard.add_rule("block_url", r"https?://\S+", category="spam", severity="MEDIUM")
```

Both are safety-validated (`InvalidPatternError` for compile errors,
excessive length, stacked/nested quantifiers) and capped per text. Rules
always run; user patterns run whenever the profile allows pattern scanning.

### Statistics

`get_statistics()` / `reset_statistics()` — texts analyzed/flagged, matches
found, cache hits/misses, accumulated time. `describe()` — engine internals
(lexicon summary, automaton size, fuzzy index size, cache stats).

---

## Custom dictionaries

```python
guard = FarsGuard()
guard.add_word(term="فروش قلابی", category="scam", severity="HIGH")
```

File formats (all UTF-8, BOM tolerated):

**JSON** — list of entries, `{"entries": [...]}`, or a term→props mapping:

```json
{
  "entries": [
    {"term": "اسپم فارسی", "category": "spam", "severity": "MEDIUM", "match_mode": "EXACT", "enabled": true}
  ]
}
```

**CSV / TSV** — optional header (`term,category,severity,match_mode,enabled`);
without a header the columns are `term[,category[,severity[,match_mode]]]`.

**TXT** — one term per line; `#` comments; optional
`term<TAB>category<TAB>severity`.

A term containing ZWNJ («بی‌شرف») is automatically indexed in both the
joined («بیشرف») and spaced («بی شرف») forms, so users' inconsistent typing
is covered either way. See `datasets/schema.json` for the formal schema.

Imports never silently overwrite: identical entries are reported as skipped,
conflicting ones abort the import with a clear error listing every conflict
unless you pass `replace=True`.

---

## Sensitivity profiles

| Profile | Flag threshold | Min severity | Fuzzy | Patterns | Behaviour |
| --- | --- | --- | --- | --- | --- |
| `LOW` | 0.82 | HIGH | off | off | Only explicit, high-severity exact matches. |
| `MEDIUM` | 0.75 | LOW | sim ≥ 0.87, dist ≤ 1 (len ≥ 6) | on | Balanced everyday moderation. |
| `HIGH` | 0.60 | LOW | dist ≤ 1 (len ≥ 5), ≤ 2 (len ≥ 9) | on | More aggressive; expect some false positives. |
| `STRICT` | 0.45 | LOW | dist ≤ 1 (len ≥ 5), ≤ 2 (len ≥ 7) | on | Maximum coverage; expect noticeably more false positives. |

Context multipliers (confidence × weight): quoted / educational / negated
contexts reduce confidence progressively from LOW (0.3–0.4) to STRICT
(0.85–0.95). Custom profiles:

```python
from farsguard import SensitivityProfile

guard.register_profile(SensitivityProfile(
    name="KIDS_CHANNEL",
    description="children channel: catch even quoted abuse",
    flag_confidence_threshold=0.5,
    context_weights={"QUOTED": 0.9, "EDUCATIONAL": 0.9, "NEGATED": 0.9},
))
guard.set_sensitivity("KIDS_CHANNEL")
```

---

## Integration examples (Bale / Telegram)

The helpers in `farsguard.integrations` are **pure functions** over plain
update dicts (Bale's bot API mirrors the Telegram shape). The core package
has no bot-SDK dependency, and the helpers **never delete messages, ban
users or change permissions** — they return a decision you act on:

```python
from farsguard import FarsGuard
from farsguard.integrations import bale

guard = FarsGuard()

def handle_update(update):
    text = bale.extract_text(update)
    if text is None:
        return
    decision = bale.decide(guard.analyze(text), block_at="HIGH", review_at="MEDIUM")
    if decision.action.value == "BLOCK":
        # YOUR code decides what happens; e.g. message a moderator.
        # FarsGuard itself will never delete or ban anything.
        print(decision.reasons, decision.recommendation)
```

`decide()` maps results to `ALLOW` / `REVIEW` / `BLOCK` recommendations;
failed analyses map to `REVIEW` (human attention) rather than silent
allowance. `suggested_reply()` returns a polite warning text you may send.

---

## Performance considerations

Measured on this machine (CPython 3.12, Debian 13, pure Python; see
`benchmarks/results_detection.json` for the full run):

| Metric | Value |
| --- | --- |
| Single-message latency (mean / p50 / p95) | 0.371 / 0.336 / 0.780 ms |
| Batch throughput | ≈ 2,600 texts/s (cache disabled) |
| Engine init (lexicon + automaton + fuzzy index) | ≈ 9.5 ms |
| Memory after init | ≈ 317 KiB |
| Memory per analysis (peak, tracemalloc) | ≈ 11 KiB |
| Long-text dictionary scan | ≈ 127k chars/s (234k-char worst case with hundreds of matches) |

Practical guidance:

- **Reuse one `FarsGuard` instance.** The automaton, fuzzy index and
  compiled patterns are built once (≈ 10 ms) and reused; instances are
  cache-enabled by default for repeated identical inputs.
- Mutating the lexicon (`add_word`, `load_wordlist`, ...) triggers a lazy
  rebuild before the next analysis and clears the result cache.
- No multiprocessing/threading is used; a single engine instance is safe to
  share for *reads* across threads (the LRU cache is lock-guarded), but
  concurrent mutation is not supported.
- Regenerate the numbers yourself: `python benchmarks/benchmark_detection.py`
  and `python benchmarks/benchmark_normalization.py`.

---

## Limitations

Stated plainly:

1. **No real dataset.** No external Persian moderation dataset could be
   bundled (none was available offline; see `docs/dataset_policy.md`).
   Detection quality depends entirely on the bundled 57-entry curated
   lexicon plus your own wordlists. Extend it for your community.
2. **No accuracy claims about real-world content.** The accuracy numbers in
   `docs/accuracy.md` were measured on a small *synthetic, self-authored*
   fixture, not on real user data.
3. **Lexicon coverage.** Slang evolves constantly; a wordlist approach
   cannot catch new terms until they are added. Context understanding is
   lexical-marker heuristics (quotes, meta-linguistic phrases, negations) —
   **not** semantic understanding, and it does not claim to measure intent.
4. **Known detection gaps** (documented, tested as such):
   digit-separated obfuscation («ک0ص») is not matched; separated roots with
   more than two separator characters («ک   ص») are not matched; low-severity
   insults are invisible to the LOW profile by design.
5. **Known false positives at higher sensitivities**: near-miss ordinary
   words («اشغال» vs «آشغال») and quoted/educational/negated usage can be
   flagged at HIGH/STRICT — that is the documented trade-off of those
   profiles. A first name similar to a term root (e.g. «کسری») can be
   flagged if you add root/STEM entries; the builtin lexicon uses EXACT
   modes to keep that case clean.
6. **Regex safety** — Python `re` has no execution timeout; FarsGuard
   mitigates with length caps, backtracking heuristics and match caps, but a
   hostile *user-supplied* pattern that defeats the heuristics could still
   be slow. Do not accept regexes from untrusted users.
7. **Single language pair** — Persian + Arabic-script variants + English
   words mixed in; other languages need your own wordlists (detection works
   on any Latin-script text you supply terms for).

---

## Project layout

```
farsguard/
    config.py, exceptions.py      # shared constants + error hierarchy
    core/                         # result model, scoring, analyzer, engine
    normalization/                # unicode tables, Persian tables, pipeline
    detection/                    # dictionary, pattern, fuzzy, context, classifier
    lexicon/                      # entry storage, validation, loaders, builtin data
    rules/                        # named custom moderation rules
    sensitivity/                  # profiles
    batch/                        # batch processor
    integrations/                 # bale.py, telegram.py (dependency-free)
    utils/                        # LRU cache, statistics
datasets/                         # schema.json + policy (no data bundled)
tests/                            # 225 pytest tests
examples/                         # runnable scripts
benchmarks/                       # benchmarks + synthetic evaluation set
docs/                             # architecture, usage, accuracy, dataset policy
```

---

## License

MIT — see [LICENSE](LICENSE). The bundled builtin lexicon is part of the
project and carries the same license. Nothing in this repository originates
from a third-party dataset.
