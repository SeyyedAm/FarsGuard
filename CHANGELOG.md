# Changelog

All notable changes to FarsGuard are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-22

### Added

- Deterministic Persian/Arabic-script normalization engine (Arabic yeh/kaf
  folding, diacritics, tatweel, ZWNJ/zero-width handling, Persian/Arabic
  digits, elongation and whitespace collapsing) with full original-offset
  preservation.
- Dictionary detection over an Aho-Corasick automaton with EXACT / STEM /
  SUBSTRING match modes, phrase matching, Persian clitic suffix handling and
  joined/spaced spelling variants.
- Pattern detection with a small built-in set of separator-tolerant
  obfuscation patterns and safety-validated user regexes (length caps,
  backtracking heuristics, match caps).
- Controlled fuzzy detection via a SymSpell-style deletion index and
  confusable-class-aware bounded Levenshtein distance, gated by sensitivity
  profiles.
- Heuristic context analysis (quoted / educational / negated / uncertain /
  abusive contexts) that reduces confidence instead of hiding matches.
- Severity system (NONE..CRITICAL) with per-term developer overrides.
- Four built-in sensitivity profiles (LOW, MEDIUM, HIGH, STRICT) plus custom
  profile registration.
- Custom wordlist system: JSON / CSV / TSV / TXT import, export, validation,
  duplicate detection, explicit (never silent) conflict handling.
- Deterministic scoring with confidence and severity kept as separate
  concepts.
- Public facade API: `analyze`, `check`, `filter`, `scan`, `analyze_many`,
  `add_word`, `load_wordlist`, `export_wordlist`, `set_sensitivity`,
  `add_pattern`, `add_rule`, custom profile registration, statistics.
- Batch processing with order preservation, per-item error isolation,
  progress callbacks and aggregate statistics.
- Dependency-free Bale/Telegram integration helpers that only analyze and
  recommend (they never delete, ban or modify anything).
- Reproducible benchmarks (latency, throughput, memory, lookup) and a
  synthetic evaluation harness computing precision/recall/F1 per profile.
- Full documentation set (README, architecture, usage, dataset policy,
  accuracy report, environment report, final report).
