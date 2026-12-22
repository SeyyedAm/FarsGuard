# Accuracy report

## Important scope statement

**No external labeled Persian dataset was available offline** (see
`dataset_policy.md` and `environment_report.md`). The metrics below are
computed on `benchmarks/eval_synthetic.jsonl` — a **synthetic,
self-authored** set of short sentences written specifically to exercise
the builtin lexicon, including deliberate false-positive traps and
two samples marked as KNOWN gaps/errors in their notes.

These numbers describe behaviour on this fixture ONLY. They are **not**
measurements on real user content, and this document makes no such claim.
When a real labeled dataset is supplied later, re-run
`benchmarks/evaluate_accuracy.py` to regenerate this file.

## Dataset

- 69 samples, 39 labelled offensive (label=1), 30 labelled clean (label=0)
- Composition: greetings/small talk, ordinary-word traps (مگه، دیگه،
  تخم مرغ، هیزم، کوسه، آکسیژن، شکسته، کلاس، اشغال، کسری-name), quoted
  and educational usage, negated usage, direct insults, threat phrases,
  English profanity, mixed-language messages, obfuscations (separators,
  elongation, typos) and two documented gaps.

## Method

- Detection: builtin lexicon (57 entries + spelling variants), builtin
  obfuscation patterns, confusable-aware fuzzy matching.
- Each profile evaluated on the identical samples; prediction =
  `AnalysisResult.is_flagged` under that profile.
- No tuning of thresholds against the fixture; profiles were fixed first.

## Results (measured)

| Profile | TP | FP | TN | FN | Precision | Recall | F1 | FP rate | FN rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LOW | 22 | 0 | 30 | 17 | 1.000 | 0.564 | 0.721 | 0.000 | 0.436 |
| MEDIUM | 38 | 0 | 30 | 1 | 1.000 | 0.974 | 0.987 | 0.000 | 0.026 |
| HIGH | 38 | 4 | 26 | 1 | 0.905 | 0.974 | 0.938 | 0.133 | 0.026 |
| STRICT | 38 | 5 | 25 | 1 | 0.884 | 0.974 | 0.927 | 0.167 | 0.026 |

Definitions: precision = TP/(TP+FP); recall = TP/(TP+FN);
FP rate = FP/(FP+TN) among clean samples; FN rate = FN/(FN+TP)
among offensive samples.

### LOW disagreements
- **FN** `تو احمق هستی` — direct insult
- **FN** `خفه شو دیگه` — dismissive harassment
- **FN** `لعنت بهت` — cursing at someone
- **FN** `این ک ص فت رو دیدی؟` — separator obfuscation of کصفت
- **FN** `حشششری هستی` — letter elongation
- **FN** `هرومزاده هستی` — confusable typo ح→ه caught by fuzzy
- **FN** `حروممزاده` — doubled-letter typo caught by fuzzy
- **FN** `چه دافی` — objectifying slang
- **FN** `سکس بی‌سنسور می‌خوام` — adult-content request
- **FN** `پورنوگرافی لینک بده` — porn request
- **FN** `تو خنگی و نفهمی` — two low-severity insults
- **FN** `عوضی مثل تو` — insult
- **FN** `مفت‌خور مثل تو` — insult with ZWNJ
- **FN** `بی‌ادب کجا رفتی` — insult
- **FN** `تو کچلی` — mild body-shaming; LOW severity but still abusive
- **FN** `فسقلی کوچولو` — insult
- **FN** `ک0ص` — KNOWN gap: digit-separated root is not currently matched (digits are word characters); counted as a false negative

### MEDIUM disagreements
- **FN** `ک0ص` — KNOWN gap: digit-separated root is not currently matched (digits are word characters); counted as a false negative

### HIGH disagreements
- **FP** `اشغال فلسطین محکوم است` — اشغال (occupation) != آشغال
- **FP** `معنی احمق در کتاب لغت چیست؟` — educational/linguistic discussion
- **FP** `لطفا لعنت نگو` — negated: asking someone NOT to curse
- **FP** `احمق نگو خواهش می‌کنم` — negated usage after the term
- **FN** `ک0ص` — KNOWN gap: digit-separated root is not currently matched (digits are word characters); counted as a false negative

### STRICT disagreements
- **FP** `اشغال فلسطین محکوم است` — اشغال (occupation) != آشغال
- **FP** `او گفت «احمق» و خندید` — quoted usage: reporting someone else's word, flagged only by STRICT (by design)
- **FP** `معنی احمق در کتاب لغت چیست؟` — educational/linguistic discussion
- **FP** `لطفا لعنت نگو` — negated: asking someone NOT to curse
- **FP** `احمق نگو خواهش می‌کنم` — negated usage after the term
- **FN** `ک0ص` — KNOWN gap: digit-separated root is not currently matched (digits are word characters); counted as a false negative
