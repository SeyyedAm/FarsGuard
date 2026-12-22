# FarsGuard Final Report

Date: 2026-12-22 · Version: 0.1.0 · Environment: Debian 13 / CPython 3.12.16
(full environment details: `environment_report.md`)

## 1. What was delivered

A complete, working, offline-first Persian text moderation library — real
implementation, not a plan. Every feature below is implemented **and**
covered by the automated test suite (225 tests, all passing).

| Area | Status | Notes |
| --- | --- | --- |
| Persian/Arabic-script normalization | done | Letter folding (ي→ی, ك→ک, hamza, ة), digits, diacritics, tatweel, ZWNJ/zero-width/bidi, elongation (runs ≥3 → 1), whitespace/punctuation; original text + per-character offset mapping preserved; both display and matching forms |
| Dictionary detection | done | Aho-Corasick (248 nodes / 64 indexed variants), EXACT/STEM/SUBSTRING modes, Persian clitic suffixes, phrase matching, joined/spaced/ZWNJ variants, separator-stripped second scan (catches «ک.صفت», blocks «کسالت»/«آکسیژن») |
| Pattern detection | done | 5 built-in separator-tolerant obfuscation patterns (critical roots only) + user regexes with safety validation (length cap, compile check, backtracking heuristics, zero-width-match rejection, match cap) |
| Fuzzy detection | done | SymSpell-style deletion index (42 terms), confusable-class-aware banded Levenshtein, profile-driven thresholds, length-based distance rules |
| Context detection | done | QUOTED / EDUCATIONAL / NEGATED / UNCERTAIN / ABUSIVE via quote pairing + lexical markers (before and after the match); contexts reduce confidence, never silently hide matches |
| Severity system | done | NONE..CRITICAL per entry/rule with per-term developer override |
| Sensitivity profiles | done | LOW/MEDIUM/HIGH/STRICT + validated custom profiles (register/get/dict) |
| Custom wordlists | done | JSON/CSV/TSV/TXT import (UTF-8, BOM tolerated), export, validation, in-file duplicate detection, explicit conflict handling (never silent overwrite), idempotent re-import |
| Scoring & results | done | Deterministic confidence (method base × context weight), severity floor, flag threshold; confidence and severity kept separate; full match list with original offsets and explanations |
| Public API | done | `analyze/check/filter/scan/analyze_many/add_word/load_wordlist/export_wordlist/set_sensitivity/add_pattern/add_rule/register_profile/get_statistics/...` — all type-annotated, documented |
| Batch processing | done | Order preservation, per-item error isolation, progress callbacks, chunked processing, aggregate statistics |
| Performance work | done | Automaton indexing, compiled pattern caching, single-pass dual normalization with C-level fast path, token memoization, linear-sweep overlap resolution |
| Integrations | done | Dependency-free Bale/Telegram helpers: update-text extraction, ALLOW/REVIEW/BLOCK decision object, suggested reply. **Never deletes, bans or modifies anything** |
| Packaging | done | Valid `pyproject.toml` (setuptools backend), name FarsGuard 0.1.0, `requires-python >= 3.9`, zero runtime dependencies, `[dev]` extra (pytest), package data (lexicon JSON + `py.typed`); verified `pip install -e .` works offline |
| Documentation | done | README (features/install/quick start/API/custom dicts/profiles/integrations/performance/limitations/license), `docs/architecture.md`, `docs/usage.md`, `docs/dataset_policy.md`, `docs/accuracy.md` (generated), `docs/environment_report.md`, this report |

## 2. Project structure

Exactly the structure specified in the brief, plus `py.typed`, the lexicon
data file, and the benchmark artifacts:

```
FarsGuard/
    farsguard/          config.py exceptions.py __init__.py (facade)
        core/           engine.py analyzer.py result.py scoring.py
        normalization/  unicode.py persian.py text.py
        detection/      dictionary.py pattern.py fuzzy.py context.py classifier.py
        lexicon/        manager.py loader.py validator.py data/builtin_lexicon.json
        rules/          engine.py models.py
        sensitivity/    profiles.py
        batch/          processor.py
        integrations/   bale.py telegram.py
        utils/          cache.py statistics.py
    datasets/           README.md schema.json          (no data bundled — by policy)
    tests/              9 test files + conftest.py     (225 tests)
    examples/           basic.py custom_wordlist.py sensitivity.py batch.py bale_integration.py
    benchmarks/         benchmark_detection.py benchmark_normalization.py evaluate_accuracy.py eval_synthetic.jsonl results_*.json
    docs/               architecture.md environment_report.md accuracy.md usage.md dataset_policy.md final_report.md
    pyproject.toml README.md LICENSE CHANGELOG.md
```

## 3. Test results

`python -m pytest tests/` → **225 passed, 0 failed, 0 skipped** (≈ 2 s).

Coverage spans every area required by the brief: Unicode normalization,
Arabic variants, ZWNJ, mixed-language messages, repeated characters,
punctuation variations, multiword expressions, custom dictionaries,
invalid dictionaries, sensitivity profiles, context handling, false
positives (13 ordinary-word traps), false negatives (8 disguised forms),
batch processing, original character offsets, empty input, very long input
(200k chars), invalid regular expressions.

## 4. Actual benchmark results

Measured by the reproducible scripts in `benchmarks/` on the build machine
(CPython 3.12.16); raw JSON in `benchmarks/results_*.json`.

**Detection** (`benchmark_detection.py`):

| Metric | Value |
| --- | --- |
| Engine init (lexicon + automaton + fuzzy index) | 9.5 ms |
| Single-message latency (300 msgs): mean / p50 / p95 / max | 0.371 / 0.336 / 0.780 / 0.818 ms |
| Batch throughput (3,000 msgs, cache off) | 2,599 texts/s |
| Memory after init | 317 KiB |
| Peak additional memory during 300 analyses | 11 KiB |
| Long-text dictionary scan (234,600 chars, 200 matches) | 1,848 ms → 126,933 chars/s |

**Normalization** (`benchmark_normalization.py`):

| Metric | Value |
| --- | --- |
| Per-call latency (short texts) | ≈ 25 µs |
| Short-text throughput | ≈ 6.3M chars/s |
| Long text (52,000 chars, offsets included) | 57.1 ms → 910,677 chars/s |

During development an O(n²) overlap-resolution path made the 234k-char
worst case take 38.7 s; profiling traced it to two `any()` generators, both
were replaced (linear sweep grouping + token memoization + distance-aware
deletion generation), a **21× speedup on the worst case** with unchanged
test results.

## 5. Dataset availability

**No external dataset was available.** The searches described in
`environment_report.md` found no local copy of ParsOffensive, Naseza, the
Persian Offensive Language Dataset, Phate, or HurtLex, and the environment
has no internet access. Nothing was fabricated: no dataset statistics,
licenses or provenance are claimed anywhere. Detection rests on the
57-entry curated builtin lexicon authored for this project (64 indexed
variants), fully extensible via the wordlist system.

## 6. Accuracy (measured, synthetic fixture)

`benchmarks/evaluate_accuracy.py` on `eval_synthetic.jsonl` — 69 samples
(39 offensive), **self-authored and synthetic**; these numbers describe the
fixture only, not real-world content (see `accuracy.md` for the full
disagreement lists):

| Profile | Precision | Recall | F1 | FP rate | FN rate |
| --- | --- | --- | --- | --- | --- |
| LOW | 1.000 | 0.564 | 0.721 | 0.000 | 0.436 |
| MEDIUM | 1.000 | 0.974 | 0.987 | 0.000 | 0.026 |
| HIGH | 0.905 | 0.974 | 0.938 | 0.129 | 0.026 |
| STRICT | 0.884 | 0.974 | 0.927 | 0.143 | 0.026 |

The only MEDIUM miss is the documented «ک0ص» digit-separated gap. HIGH/STRICT
false positives are the documented trade-offs (aggressive fuzzy catching
«اشغال»≈«آشغال»; quoted/educational/negated contexts still flagged). LOW
misses are its severity floor by design. No training was done; nothing is
tuned against the fixture.

## 7. Known limitations

1. No real-world labeled data → no real-world accuracy claims; the builtin
   lexicon (57 terms) is small and must be extended per community.
2. Documented detection gaps: digit-separated roots («ک0ص»), roots separated
   by > 2 characters, LOW-profile blindness to low-severity terms.
3. Documented HIGH/STRICT false-positive trade-offs (near-miss ordinary
   words, quoted/educational/negated usage).
4. Context analysis is lexical-marker heuristics — no semantic understanding
   is claimed anywhere.
5. Python `re` has no timeout; regex safety relies on validation heuristics
   and caps — do not accept regexes from untrusted users.
6. No multiprocessing/threading; reads are thread-safe, concurrent mutation
   of one instance is not supported.
7. Persian + Arabic-script variants + mixed English only; other languages
   need user wordlists (exact/STEM/SUBSTRING modes work for any script).

## 8. Remaining work (not started, by design)

- Real-dataset evaluation and threshold calibration (blocked on data
  availability; the harness is ready).
- A trained statistical classifier (requires a labeled corpus; the current
  classifier is a documented deterministic ensemble).
- Official PyPI publication (packaging is prepared; nothing was published).
- Optional multiprocessing for very large batch jobs (no benchmark evidence
  of need — single-threaded throughput is ≈ 2,600 texts/s).

## 9. Verification checklist

- [x] All source files compile; imports verified from source tree and from an
      offline `pip install -e .`
- [x] 225/225 tests pass (pytest 9.0.2)
- [x] All 5 examples run successfully
- [x] Both benchmarks run and persist JSON results
- [x] Accuracy harness runs and regenerates `docs/accuracy.md`
- [x] Packaging metadata parses (`tomllib`); version 0.1.0 consistent
      (`pyproject.toml`, `config.LIBRARY_VERSION`, `farsguard.__version__`)
- [x] Zero runtime dependencies; no network imports; offline operation verified
- [x] No TODO/FIXME/placeholder markers in source (`grep` clean)
- [x] No modifications outside the project directory (git status: only
      `FarsGuard/` and the agent's `scripts/` scratch dir are new)
