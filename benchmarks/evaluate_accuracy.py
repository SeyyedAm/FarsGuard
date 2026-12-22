"""Accuracy evaluation over the synthetic labeled set, per sensitivity profile.

The dataset (benchmarks/eval_synthetic.jsonl) is SYNTHETIC and self-authored:
labels describe intended moderation behaviour, not annotations of real user
content. Metrics are indicative only — see docs/accuracy.md and
docs/dataset_policy.md.

Run from the project root:  python benchmarks/evaluate_accuracy.py
Writes: benchmarks/results_accuracy.json and docs/accuracy.md.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "benchmarks" / "eval_synthetic.jsonl"
RESULTS = ROOT / "benchmarks" / "results_accuracy.json"
ACCURACY_DOC = ROOT / "docs" / "accuracy.md"

PROFILES = ("LOW", "MEDIUM", "HIGH", "STRICT")


def load_dataset() -> list:
    samples = []
    with DATASET.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            record = json.loads(line)
            samples.append(record)
    return samples


def metrics_for(samples: list, profile: str) -> dict:
    guard = FarsGuard(enable_cache=False)
    guard.set_sensitivity(profile)
    tp = fp = tn = fn = 0
    disagreements = []
    start = time.perf_counter()
    for record in samples:
        result = guard.analyze(record["text"])
        predicted = result.is_flagged
        actual = bool(record["label"])
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
            disagreements.append(("FP", record["text"], record.get("note", "")))
        elif not predicted and not actual:
            tn += 1
        else:
            fn += 1
            disagreements.append(("FN", record["text"], record.get("note", "")))
    elapsed = time.perf_counter() - start

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall) if precision + recall else 0.0
    )
    fp_rate = fp / (fp + tn) if fp + tn else 0.0
    fn_rate = fn / (fn + tp) if fn + tp else 0.0
    return {
        "profile": profile,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "false_positive_rate": round(fp_rate, 3),
        "false_negative_rate": round(fn_rate, 3),
        "elapsed_seconds": round(elapsed, 3),
        "disagreements": disagreements,
    }


def write_doc(all_results: list, dataset_size: int, positives: int) -> None:
    lines = [
        "# Accuracy report",
        "",
        "## Important scope statement",
        "",
        "**No external labeled Persian dataset was available offline** (see",
        "`dataset_policy.md` and `environment_report.md`). The metrics below are",
        "computed on `benchmarks/eval_synthetic.jsonl` — a **synthetic,",
        "self-authored** set of short sentences written specifically to exercise",
        "the builtin lexicon, including deliberate false-positive traps and",
        "two samples marked as KNOWN gaps/errors in their notes.",
        "",
        f"These numbers describe behaviour on this fixture ONLY. They are **not**",
        "measurements on real user content, and this document makes no such claim.",
        "When a real labeled dataset is supplied later, re-run",
        "`benchmarks/evaluate_accuracy.py` to regenerate this file.",
        "",
        "## Dataset",
        "",
        f"- {dataset_size} samples, {positives} labelled offensive (label=1), "
        f"{dataset_size - positives} labelled clean (label=0)",
        "- Composition: greetings/small talk, ordinary-word traps (مگه، دیگه،",
        "  تخم مرغ، هیزم، کوسه، آکسیژن، شکسته، کلاس، اشغال، کسری-name), quoted",
        "  and educational usage, negated usage, direct insults, threat phrases,",
        "  English profanity, mixed-language messages, obfuscations (separators,",
        "  elongation, typos) and two documented gaps.",
        "",
        "## Method",
        "",
        "- Detection: builtin lexicon (57 entries + spelling variants), builtin",
        "  obfuscation patterns, confusable-aware fuzzy matching.",
        "- Each profile evaluated on the identical samples; prediction =",
        "  `AnalysisResult.is_flagged` under that profile.",
        "- No tuning of thresholds against the fixture; profiles were fixed first.",
        "",
        "## Results (measured)",
        "",
        "| Profile | TP | FP | TN | FN | Precision | Recall | F1 | FP rate | FN rate |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in all_results:
        lines.append(
            f"| {r['profile']} | {r['tp']} | {r['fp']} | {r['tn']} | {r['fn']} "
            f"| {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} "
            f"| {r['false_positive_rate']:.3f} | {r['false_negative_rate']:.3f} |"
        )
    lines += ["", "Definitions: precision = TP/(TP+FP); recall = TP/(TP+FN);",
              "FP rate = FP/(FP+TN) among clean samples; FN rate = FN/(FN+TP)",
              "among offensive samples.", ""]
    for r in all_results:
        if r["disagreements"]:
            lines.append(f"### {r['profile']} disagreements")
            for kind, text, note in r["disagreements"]:
                lines.append(f"- **{kind}** `{text}` — {note}")
            lines.append("")

    ACCURACY_DOC.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    samples = load_dataset()
    positives = sum(1 for s in samples if s["label"])
    print(f"dataset: {len(samples)} samples ({positives} offensive)")

    results = []
    for profile in PROFILES:
        result = metrics_for(samples, profile)
        results.append(result)
        print(
            f"{profile:8} precision={result['precision']:.3f} "
            f"recall={result['recall']:.3f} F1={result['f1']:.3f} "
            f"FP={result['fp']} FN={result['fn']}"
        )

    payload = {
        "dataset": {
            "file": "benchmarks/eval_synthetic.jsonl",
            "samples": len(samples),
            "positives": positives,
            "synthetic": True,
        },
        "profiles": [{k: v for k, v in r.items() if k != "disagreements"}
                     for r in results],
        "disagreements": {r["profile"]: r["disagreements"] for r in results},
    }
    RESULTS.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    write_doc(results, len(samples), positives)
    print(f"\nsaved -> {RESULTS}")
    print(f"saved -> {ACCURACY_DOC}")


if __name__ == "__main__":
    main()
