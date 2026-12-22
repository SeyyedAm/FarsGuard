"""Reproducible detection benchmarks: latency, throughput, memory, lookup.

Run from the project root:  python benchmarks/benchmark_detection.py
Results are printed and written to benchmarks/results_detection.json.
All numbers come from the actual run — nothing is hardcoded.
"""

import json
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard

RESULTS_PATH = Path(__file__).resolve().parent / "results_detection.json"

# Deterministic synthetic chat corpus (fixed templates + fixed fillers).
TEMPLATES = [
    "سلام خوبی {name}؟",
    "{name} جان فایل رو فرستادی؟",
    "جلسه فردا ساعت {n} است لطفا دیر نکن",
    "تو احمق هستی {name}",
    "این بی\u200cشرف دوباره دروغ گفت",
    "کی این ک ص فت رو نوشته؟",
    "متن {name} رو تو کانال بذار لطفا",
    "می\u200cکشمت دیگه {name}",
    "مرسی از کمک {name} واقعا ممنون",
    "حرومزاده پشتیبانی جواب نمیده",
    "سفارشم کی می\u200cرسه؟ شماره پیگیری {n}",
    "چه فیلم مسخره\u200cای، مفت\u200cخورها ساختنش",
]
NAMES = ["سارا", "رضا", "امیر", "نیما", "مریم", "پویا", "الهام", "کامران"]


def build_corpus(count: int) -> list:
    corpus = []
    for i in range(count):
        template = TEMPLATES[i % len(TEMPLATES)]
        corpus.append(
            template.format(name=NAMES[i % len(NAMES)], n=i % 60 + 1)
        )
    return corpus


def main() -> None:
    print("FarsGuard detection benchmarks")
    print("=" * 60)

    # -- setup --------------------------------------------------------------
    tracemalloc.start()
    t0 = time.perf_counter()
    guard = FarsGuard(enable_cache=False)
    build_seconds = time.perf_counter() - t0
    init_mem = tracemalloc.get_traced_memory()[0]

    engine = guard._engine
    dict_stats = engine._dictionary.stats()
    print(f"engine init            : {build_seconds * 1000:.1f} ms")
    print(f"indexed variants       : {dict_stats['indexed_variants']}")
    print(f"automaton nodes        : {dict_stats['automaton_nodes']}")
    print(f"fuzzy indexed terms    : {engine._fuzzy.indexed_terms}")

    corpus = build_corpus(300)
    corpus_10k = build_corpus(3000)

    # -- warmup -------------------------------------------------------------
    for text in corpus[:30]:
        guard.analyze(text)

    # -- 1) single-message latency ------------------------------------------
    latencies = []
    for text in corpus:
        start = time.perf_counter()
        guard.analyze(text)
        latencies.append((time.perf_counter() - start) * 1000)
    latencies.sort()
    p50 = statistics.median(latencies)
    p95 = latencies[int(len(latencies) * 0.95) - 1]
    print("\n1) single-message latency (300 messages):")
    print(f"   mean {statistics.mean(latencies):.3f} ms | "
          f"p50 {p50:.3f} ms | p95 {p95:.3f} ms | "
          f"max {max(latencies):.3f} ms")

    # -- 2) batch throughput --------------------------------------------------
    start = time.perf_counter()
    results = guard.analyze_many(corpus_10k)
    elapsed = time.perf_counter() - start
    throughput = len(corpus_10k) / elapsed
    flagged = sum(1 for r in results if r.is_flagged)
    print(f"\n2) batch throughput ({len(corpus_10k)} messages):")
    print(f"   {elapsed:.2f} s total | {throughput:,.0f} texts/s | "
          f"{flagged} flagged")

    # -- 3) memory ------------------------------------------------------------
    tracemalloc.reset_peak()
    start_mem, _ = tracemalloc.get_traced_memory()
    for text in corpus:
        guard.analyze(text)
    peak = tracemalloc.get_traced_memory()[1]
    print(f"\n3) memory (tracemalloc):")
    print(f"   after init: {init_mem / 1024:.0f} KiB | "
          f"peak during 300 analyses: {(peak - start_mem) / 1024:.0f} KiB additional")

    # -- 4) dictionary lookup on a long text ----------------------------------
    long_text = ("سلام این پیام طولانی تستی است خفه شو دیگه و بی\u200cشرف " * 4600)
    assert len(long_text) > 100_000
    start = time.perf_counter()
    result = guard.analyze(long_text)
    lookup_seconds = time.perf_counter() - start
    chars_per_second = len(long_text) / lookup_seconds
    print(f"\n4) dictionary lookup ({len(long_text):,} chars):")
    print(f"   {lookup_seconds * 1000:.1f} ms | {chars_per_second:,.0f} chars/s | "
          f"{len(result.matches)} matches found")

    results_payload = {
        "python": sys.version.split()[0],
        "engine_init_ms": round(build_seconds * 1000, 2),
        "indexed_variants": dict_stats["indexed_variants"],
        "automaton_nodes": dict_stats["automaton_nodes"],
        "fuzzy_indexed_terms": engine._fuzzy.indexed_terms,
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 3),
            "p50": round(p50, 3),
            "p95": round(p95, 3),
            "max": round(max(latencies), 3),
            "messages": len(corpus),
        },
        "batch": {
            "texts": len(corpus_10k),
            "elapsed_seconds": round(elapsed, 3),
            "throughput_texts_per_second": round(throughput, 0),
            "flagged": flagged,
        },
        "memory_kib": {
            "after_init": round(init_mem / 1024, 0),
            "peak_additional_during_300_analyses": round((peak - start_mem) / 1024, 0),
        },
        "long_text_lookup": {
            "chars": len(long_text),
            "ms": round(lookup_seconds * 1000, 1),
            "chars_per_second": round(chars_per_second, 0),
            "matches": len(result.matches),
        },
    }
    RESULTS_PATH.write_text(
        json.dumps(results_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nsaved -> {RESULTS_PATH}")


if __name__ == "__main__":
    main()
