"""Reproducible normalization benchmarks.

Run from the project root:  python benchmarks/benchmark_normalization.py
Results are printed and written to benchmarks/results_normalization.json.
"""

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard.normalization import TextNormalizer

RESULTS_PATH = Path(__file__).resolve().parent / "results_normalization.json"

SAMPLES = [
    "سلام خوبی؟ چطوری",
    "تو بی\u200cشرف هستی، کیر توز نه",
    "متن فارسی با ۱۲۳ عدد و ؟؟؟ علامت",
    "Hello mixed با English متن",
    "کــــصفتـــت!!! یعنی چییییی",
    "سلام   با    فاصله\u200cهای    زیاد",
]


def main() -> None:
    normalizer = TextNormalizer()
    total_chars = sum(len(s) for s in SAMPLES)
    print("FarsGuard normalization benchmarks")
    print("=" * 60)

    # warmup
    for _ in range(50):
        for s in SAMPLES:
            normalizer.normalize(s, keep_zwnj=False)

    # display form (ZWNJ kept)
    latencies_display = []
    for _ in range(2000):
        for s in SAMPLES:
            start = time.perf_counter()
            normalizer.normalize(s, keep_zwnj=True)
            latencies_display.append(time.perf_counter() - start)

    # matching form (ZWNJ removed)
    latencies_matching = []
    for _ in range(2000):
        for s in SAMPLES:
            start = time.perf_counter()
            normalizer.normalize(s, keep_zwnj=False)
            latencies_matching.append(time.perf_counter() - start)

    avg_display_chars = total_chars / statistics.mean(latencies_display)
    avg_matching_chars = total_chars / statistics.mean(latencies_matching)

    print(f"per-call latency (display, ZWNJ kept)    : "
          f"{statistics.mean(latencies_display) * 1e6:.1f} µs")
    print(f"per-call latency (matching, ZWNJ removed): "
          f"{statistics.mean(latencies_matching) * 1e6:.1f} µs")
    print(f"throughput display  : {avg_display_chars:,.0f} chars/s")
    print(f"throughput matching : {avg_matching_chars:,.0f} chars/s")

    # long text (offsets overhead included)
    long_text = SAMPLES[3] * 2000  # ~44k chars mixed Persian/English
    start = time.perf_counter()
    nt = normalizer.normalize(long_text, keep_zwnj=False)
    long_seconds = time.perf_counter() - start
    assert len(nt.offsets) == len(nt.text)
    print(f"long text ({len(long_text):,} chars): "
          f"{long_seconds * 1000:.1f} ms | "
          f"{len(long_text) / long_seconds:,.0f} chars/s (offsets included)")

    payload = {
        "python": sys.version.split()[0],
        "per_call_latency_us": {
            "display_keep_zwnj": round(statistics.mean(latencies_display) * 1e6, 1),
            "matching_strip_zwnj": round(statistics.mean(latencies_matching) * 1e6, 1),
        },
        "throughput_chars_per_second": {
            "display_keep_zwnj": round(avg_display_chars, 0),
            "matching_strip_zwnj": round(avg_matching_chars, 0),
        },
        "long_text": {
            "chars": len(long_text),
            "ms": round(long_seconds * 1000, 1),
            "chars_per_second": round(len(long_text) / long_seconds, 0),
        },
    }
    RESULTS_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nsaved -> {RESULTS_PATH}")


if __name__ == "__main__":
    main()
