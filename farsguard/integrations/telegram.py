"""Optional Telegram integration helpers for FarsGuard.

**Design contract (important):**

* This module is fully independent from the FarsGuard core: it imports only
  for type hints and never requires the ``python-telegram-bot`` package.
  It operates on plain Telegram *update dicts* (the same JSON shape the Bot
  API delivers, whether fetched manually or via any bot framework).
* These helpers NEVER delete messages, NEVER ban or restrict users and NEVER
  modify chat permissions. They only *analyze*, produce a
  :class:`ModerationDecision`, and let the application developer decide what
  to do with it. The decision object contains a ``recommendation`` string the
  developer is free to ignore.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..config import Severity
from ..core.result import AnalysisResult

#: Update keys that can carry a message-like object (Bot API 1:1).
_MESSAGE_KEYS = ("message", "edited_message", "channel_post", "edited_channel_post")


@enum.unique
class ModerationAction(str, enum.Enum):
    ALLOW = "ALLOW"
    REVIEW = "REVIEW"
    BLOCK = "BLOCK"


@dataclass
class ModerationDecision:
    """What FarsGuard recommends a bot do with a message. Nothing is enforced
    automatically; the caller decides."""

    action: ModerationAction
    severity: Severity
    confidence: float
    is_flagged: bool
    reasons: List[str] = field(default_factory=list)
    recommendation: str = ""
    result: Optional[AnalysisResult] = None

    @property
    def should_review(self) -> bool:
        return self.action is not ModerationAction.ALLOW

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "severity": self.severity.name,
            "confidence": round(self.confidence, 4),
            "is_flagged": self.is_flagged,
            "reasons": list(self.reasons),
            "recommendation": self.recommendation,
        }


def decide(
    result: AnalysisResult,
    *,
    block_at: "Severity | str" = Severity.HIGH,
    review_at: "Severity | str" = Severity.MEDIUM,
) -> ModerationDecision:
    """Map an analysis result to a recommendation for a Telegram bot.

    - severity >= ``block_at``  -> BLOCK recommendation
    - flagged or severity >= ``review_at`` -> REVIEW recommendation
    - otherwise                 -> ALLOW
    - analysis errors map to REVIEW (a human should look at it) rather than
      silently allowing unanalyzed content.
    """
    block_severity = Severity.from_string(block_at)
    review_severity = Severity.from_string(review_at)

    if result.error:
        return ModerationDecision(
            action=ModerationAction.REVIEW,
            severity=Severity.NONE,
            confidence=0.0,
            is_flagged=False,
            reasons=[f"analysis failed: {result.error}"],
            recommendation="Analysis failed; route the message to human review.",
            result=result,
        )

    reasons: List[str] = []
    if result.is_flagged:
        cats = ", ".join(result.categories)
        reasons.append(
            f"flagged by profile {result.profile_name} "
            f"(severity={result.severity.name}, confidence={result.confidence:.2f}, "
            f"categories={cats})"
        )
        for m in result.flagged_matches[:3]:
            reasons.append(
                f"{m.method} match {m.term!r} at chars {m.start}-{m.end} "
                f"context={m.context_label}"
            )

    if result.severity >= block_severity:
        action = ModerationAction.BLOCK
        recommendation = (
            "Severity reached the block threshold. Consider deleting or "
            "holding the message — the decision is yours; FarsGuard takes no "
            "action by itself."
        )
    elif result.is_flagged or result.severity >= review_severity:
        action = ModerationAction.REVIEW
        recommendation = (
            "Flagged below the block threshold; consider a moderator queue "
            "or a soft warning — the decision is yours."
        )
    else:
        action = ModerationAction.ALLOW
        recommendation = "No configured threshold reached; allow."
    return ModerationDecision(
        action=action,
        severity=result.severity,
        confidence=result.confidence,
        is_flagged=result.is_flagged,
        reasons=reasons,
        recommendation=recommendation,
        result=result,
    )


def extract_text(update: Dict[str, Any]) -> Optional[str]:
    """Extract the text/caption from a Telegram-style update dict.

    Returns ``None`` when the update carries no analyzable text (photos,
    stickers, polls, callback queries without message text, ...).
    """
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


def suggested_reply(result: AnalysisResult, language: str = "fa") -> str:
    """A polite, pre-written warning message the developer MAY send. Nothing
    is sent automatically."""
    if language.lower() in ("fa", "fa_ir", "persian"):
        return (
            "یادآوری: این فضا برای گفت‌وگوی محترمانه است. لطفاً از زبان "
            "توهین‌آمیز استفاده نکنید. (بررسی‌شده توسط فارس‌گارد)"
        )
    return (
        "Friendly reminder: please keep the conversation respectful and avoid "
        "offensive language. (reviewed by FarsGuard)"
    )


def build_decision_payload(
    chat_id: Any, message_id: Any, decision: ModerationDecision
) -> Dict[str, Any]:
    """A plain logging/reporting payload. This helper performs NO API calls —
    it never deletes, edits or restricts anything."""
    return {
        "chat_id": chat_id,
        "message_id": message_id,
        "moderation": decision.to_dict(),
    }


__all__ = [
    "ModerationAction",
    "ModerationDecision",
    "decide",
    "extract_text",
    "suggested_reply",
    "build_decision_payload",
]
