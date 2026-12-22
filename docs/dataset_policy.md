# Dataset Policy

## 1. What ships with FarsGuard

**No third-party dataset ships with this project.** The only linguistic data
bundled is:

1. `farsguard/lexicon/data/builtin_lexicon.json` — a curated moderation
   lexicon of 57 base terms (plus automatic joined/spaced spelling variants,
   64 indexed forms) **authored for this project**. Its provenance is
   "FarsGuard developers"; its license is the project's MIT license. No
   external wordlist, corpus or dataset contributed to it, and no external
   statistics are cited about it.
2. `benchmarks/eval_synthetic.jsonl` — a synthetic, self-authored evaluation
   fixture (69 short sentences) written to exercise the detectors,
   including deliberate false-positive traps and two samples marked as
   known gaps. It is **not** a dataset of real user content and must not be
   presented as one.

## 2. What was searched and not found

During the build (2026-12-22, see `environment_report.md`), the local
environment was searched for: ParsOffensive, Naseza, the Persian Offensive
Language Dataset, Phate, HurtLex, and any Persian normalization resources or
slang dictionaries. **None were found**, and no internet access existed to
obtain them. Consequently:

- no dataset statistics, license claims, or provenance notes about external
  datasets appear anywhere in this project;
- no accuracy numbers about real-world corpora are reported anywhere;
- `docs/accuracy.md` is explicitly scoped to the synthetic fixture.

## 3. Adding a dataset later

The evaluation harness consumes JSONL with `{"text": str, "label": 0|1}`
(`datasets/schema.json`). When a real labeled dataset becomes available:

1. **Provenance first.** Record in `datasets/README.md`: source URL,
   publisher, version/date, and the exact files obtained.
2. **License check.** Record the license and verify redistribution is
   permitted. Datasets such as HurtLex carry specific non-commercial or
   research-only terms — do not commit files whose license you cannot
   verify. If redistribution is not permitted, keep the file local and
   reference it by path in the evaluation script.
3. **Do not modify raw data.** Keep raw files as obtained; document any
   preprocessing in a separate, clearly-named file.
4. **Partition hygiene.** If you train or tune anything, use disjoint
   train/validation/test partitions and remove exact/near duplicates across
   partitions (FarsGuard's current release trains nothing — this matters
   for future work).
5. **Re-measure and regenerate.** Run `benchmarks/evaluate_accuracy.py`
   against the new file and regenerate `docs/accuracy.md` so the reported
   metrics always come from a measured run of the current code.

## 4. Content policy for the builtin lexicon

- Terms are included for **detection purposes only**; inclusion is not an
  endorsement or a claim about any person or group.
- Severity/category are editorial judgments of the FarsGuard authors and
  are meant to be **overridden by developers** for their communities
  (`set_word_severity`, `update_word`, custom wordlists).
- Ordinary words that merely *contain* an offensive substring are excluded
  or given conservative match modes/metadata (e.g. هیز was left out because
  هیزم "firewood" is common; تخم is excluded because تخم مرغ "egg" is
  common; کس uses EXACT mode with compound entries so کسالت/کسری stay
  clean). Where a legitimate word was likely to be flagged, the safer
  matching mode won.
