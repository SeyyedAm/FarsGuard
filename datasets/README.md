# Datasets directory

**Status: no external dataset is bundled with FarsGuard.**

During the build (see `docs/environment_report.md`) the local environment was
searched for the Persian moderation datasets named in the project brief —
ParsOffensive, Naseza, the Persian Offensive Language Dataset, Phate and
HurtLex — as well as any Persian normalization resources or slang
dictionaries. **None were found**, and the build environment has no internet
access, so none could be downloaded.

Consequences, stated honestly:

1. **Nothing in this directory is a real, externally-sourced dataset.** The
   detection quality of FarsGuard rests on the curated built-in lexicon at
   `farsguard/lexicon/data/builtin_lexicon.json` (authored for this project,
   MIT-licensed as part of the package) — not on any research corpus.
2. The only labeled data shipped here is `eval_synthetic.jsonl` (see
   `benchmarks/`), a **synthetic, self-authored** set of ~60 short sentences
   hand-written to exercise the detectors, including deliberate false-positive
   traps. Its labels reflect the intended moderation behaviour of the builtin
   lexicon, not annotations of real user content. Metrics computed on it
   (`docs/accuracy.md`) are **indicative only** — they are not claims about
   real-world performance and no such performance numbers are reported
   anywhere in this project.
3. The `schema.json` in this directory describes the two JSON formats the
   library consumes: custom wordlists (§9 of the design) and labeled
   evaluation datasets (§16). Supplying a real labeled dataset later enables
   the existing evaluation harness (`benchmarks/evaluate_accuracy.py`)
   without any code changes.

## Redistributing datasets later

If you add a dataset to this directory, before redistributing it you must:

1. Record its provenance (URL, publisher, version/date) in this README.
2. Record its license and confirm redistribution is permitted by that license.
3. Keep the raw data unmodified (do not relabel silently); document any
   preprocessing in a separate file.
4. Re-run `benchmarks/evaluate_accuracy.py` and regenerate `docs/accuracy.md`
   so reported metrics always come from measured runs.

See `docs/dataset_policy.md` for the full policy.
