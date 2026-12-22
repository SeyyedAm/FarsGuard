"""Optional Bale (bale.ai) bot integration helpers for FarsGuard.

Bale's bot HTTP API mirrors the Telegram Bot API for message updates, so the
same update-dict handling applies. Like the Telegram helpers, these functions
NEVER delete messages, NEVER ban users and NEVER change permissions — they
analyze and return a :class:`ModerationDecision` for the developer to act on.
No Bale SDK is required (Bale has no official Python SDK); if you use an HTTP
client, keep it in YOUR application code.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..config import Severity
from ..core.result import AnalysisResult
from .telegram import (
    ModerationAction,
    ModerationDecision,  # re-exported for a single import site
    _MESSAGE_KEYS,
)


def extract_text(update: Dict[str, Any]) -> Optional[str]:
    """Extract text/caption from a Bale bot update dict (same shape as
    Telegram: ``message``/``edited_message`` with ``text``/``caption``)."""
    if not isinstance(update, dict):
        return None
    for key in _MESSAGE_KEYS:
        message = update.get(key)
        if not isinstance(message, dict):
            continue
        for field_name in ("text", "caption"):
            value = message.get(field_name)
            if isinstance(value, str) and value.strip():
                return value
    return None


def decide(
    result: AnalysisResult,
    *,
    block_at: "Severity | str" = Severity.HIGH,
    review_at: "Severity | str" = Severity.MEDIUM,
) -> ModerationDecision:
    """Same decision policy as the Telegram helper (see
    :func:`farsguard.integrations.telegram.decide`). Returns a recommendation
    only — never enforces anything."""
    from .telegram import decide as _decide

    return _decide(result, block_at=block_at, review_at=review_at)


def suggested_reply(result: AnalysisResult, language: str = "fa") -> str:
    """Polite warning text the developer MAY send to the Bale chat."""
    from .telegram import suggested_reply as _reply

    return _reply(result, language=language)


def build_decision_payload(
    chat_id: Any, message_id: Any, decision: ModerationDecision
) -> Dict[str, Any]:
    """Plain logging payload; performs no API calls."""
    from .telegram import build_decision_payload as _payload

    return _payload(chat_id, message_id, decision)


__all__ = [
    "ModerationAction",
    "ModerationDecision",
    "decide",
    "extract_text",
    "suggested_reply",
    "build_decision_payload",
]
