"""Optional, dependency-free integrations (Bale, Telegram).

These helpers never send API requests, never delete messages, never ban
users and never change permissions; they analyze and return decisions for
the application developer to act on.
"""

from .telegram import ModerationAction, ModerationDecision, decide, extract_text
from .bale import (
    build_decision_payload,
    extract_text as bale_extract_text,
)
from .telegram import (
    build_decision_payload as telegram_build_decision_payload,
    extract_text as telegram_extract_text,
    suggested_reply,
)

__all__ = [
    "ModerationAction",
    "ModerationDecision",
    "decide",
    "extract_text",
    "suggested_reply",
    "build_decision_payload",
    "telegram_extract_text",
    "telegram_build_decision_payload",
    "bale_extract_text",
]
