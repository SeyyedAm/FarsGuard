"""Basic FarsGuard usage: analyze, check, filter, scan.

Run from the project root:  python examples/basic.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard

guard = FarsGuard()

samples = [
    "سلام خوبی؟",
    "تو واقعا احمق هستی",
    "این بی‌شرف دروغ گفت",
    "چه فیلم مسخره‌ای، حرومزاده‌ها",
    "می‌کشمت اگه ادامه بدی",
]

for text in samples:
    result = guard.analyze(text)
    print(f"text        : {text}")
    print(f"normalized  : {result.normalized_text}")
    print(f"flagged     : {result.is_flagged}")
    print(f"severity    : {result.severity.name}")
    print(f"confidence  : {result.confidence:.2f}")
    for match in result.matches:
        print(
            f"  match     : {match.matched_text!r} at chars "
            f"{match.start}-{match.end} (term={match.term!r}, "
            f"category={match.category}, method={match.method}, "
            f"context={match.context_label})"
        )
    print()

print("check():", guard.check("احمق هستی"), guard.check("سلام"))
print("filter():", guard.filter("تو احمق هستی ولی حرومزاده نیستی"))
print("scan():", [(m.term, m.start, m.end) for m in guard.scan("حرومزاده اینجا")])
