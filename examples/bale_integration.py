"""Bale bot integration: analyze an incoming update and decide what to do.

IMPORTANT: FarsGuard helpers never delete messages, never ban users and never
change permissions. They return a decision object; YOUR bot decides what to
do with it.

Run from the project root:  python examples/bale_integration.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard
from farsguard.integrations import bale

guard = FarsGuard()

# A Bale bot update (Bale's bot HTTP API mirrors the Telegram update shape).
updates = [
    {
        "update_id": 1,
        "message": {
            "message_id": 101,
            "chat": {"id": 5501, "type": "group"},
            "from": {"id": 9001, "first_name": "Sara"},
            "text": "سلام دوستان، دوره جدید شروع میشه؟",
        },
    },
    {
        "update_id": 2,
        "message": {
            "message_id": 102,
            "chat": {"id": 5501, "type": "group"},
            "from": {"id": 9002, "first_name": "Unknown"},
            "text": "تو حرومزاده پشتیبانی بی‌شرف",
        },
    },
    {
        "update_id": 3,
        "message": {
            "message_id": 103,
            "chat": {"id": 5501, "type": "group"},
            "from": {"id": 9003, "first_name": "Reza"},
            "photo": {},           # a photo: no analyzable text
        },
    },
]

for update in updates:
    text = bale.extract_text(update)
    if text is None:
        print(f"update {update['update_id']}: no text to analyze -> skip")
        continue

    result = guard.analyze(text)
    decision = bale.decide(result, block_at="HIGH", review_at="MEDIUM")

    print(f"update {update['update_id']}: action={decision.action.value} "
          f"severity={decision.severity.name}")
    for reason in decision.reasons:
        print(f"  - {reason}")
    if decision.action.value != "ALLOW":
        # The developer decides; this is only a suggestion:
        print("  suggestion:", decision.recommendation)
        print("  possible reply:", bale.suggested_reply(result))
    # NOTE: nothing is deleted or enforced here — by design.
