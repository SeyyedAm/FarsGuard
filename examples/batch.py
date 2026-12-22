"""Batch analysis with progress callbacks, per-item error isolation and
aggregate statistics.

Run from the project root:  python examples/batch.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard

guard = FarsGuard()

messages = [
    "سلام، سفارش من کی می‌رسه؟",
    "تو احمق هستی",
    "پشتیبانی لطفا جواب بدید",
    None,                        # broken item: captured, batch continues
    "این ک ص فت رو نوشتن",
    "ممنون از راهنماییتون",
    "حرومزاده پشتیبانی",
] * 30                         # 210 messages

progress_log = []


def on_progress(batch_index: int, processed: int, total) -> None:
    progress_log.append((batch_index, processed))
    if batch_index % 10 == 0:
        print(f"  batch {batch_index}: {processed}/{total if total else '?'} processed")


results = guard.analyze_many(messages, batch_size=50, on_progress=on_progress)

flagged = [r for r in results if r.is_flagged]
errors = [r for r in results if r.error]
print(f"\ntotal={len(results)} flagged={len(flagged)} errors={len(errors)}")
same_order = all(
    r.original_text == text
    for text, r in zip(messages, results)
    if text is not None
)
print("order preserved:", same_order)

from farsguard.batch.processor import BatchProcessor

report = BatchProcessor(guard).process(messages, batch_size=50)
print("stats:", {k: v for k, v in report.stats.items() if k != "by_category"})
print("by_category:", report.stats["by_category"])
