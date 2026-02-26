"""Voting & debate utilities for the AI committee."""

from __future__ import annotations

import time
import logging
from collections import deque

from persistence.models import AgentDecision

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# RPM budget tracker  (max 15 requests per minute for Gemini free tier)
# ---------------------------------------------------------------------------

_MAX_RPM = 15


class RPMTracker:
    """Sliding-window rate limiter that tracks Gemini API calls per minute."""

    def __init__(self, max_rpm: int = _MAX_RPM) -> None:
        self.max_rpm = max_rpm
        self._timestamps: deque[float] = deque()

    def _purge_old(self) -> None:
        now = time.monotonic()
        while self._timestamps and now - self._timestamps[0] > 60.0:
            self._timestamps.popleft()

    @property
    def remaining(self) -> int:
        """How many calls are still available in the current window."""
        self._purge_old()
        return max(0, self.max_rpm - len(self._timestamps))

    def can_call(self, n: int = 1) -> bool:
        """Return ``True`` if *n* calls fit within the RPM budget."""
        self._purge_old()
        return len(self._timestamps) + n <= self.max_rpm

    def record(self, n: int = 1) -> None:
        """Record *n* API calls at the current time."""
        now = time.monotonic()
        for _ in range(n):
            self._timestamps.append(now)

    async def wait_if_needed(self, n: int = 1) -> None:
        """Block until *n* calls can be made without exceeding RPM."""
        import asyncio

        while not self.can_call(n):
            self._purge_old()
            if self._timestamps:
                wait = 60.0 - (time.monotonic() - self._timestamps[0]) + 0.1
            else:
                wait = 0.1
            logger.info("RPM limit reached — sleeping %.1fs", wait)
            await asyncio.sleep(wait)


# ---------------------------------------------------------------------------
# Debate helpers
# ---------------------------------------------------------------------------

_AGENT_LABELS = ["Chart", "News", "Whale"]


def should_debate(decisions: list[AgentDecision]) -> bool:
    """Return ``True`` if 2 or more agents disagree on the action.

    The debate round is triggered when at least two different ``action``
    values are present among the three analyst decisions.
    """
    actions = {d.action for d in decisions}
    return len(actions) >= 2


def create_debate_prompt(
    agent_label: str,
    agent_decision: AgentDecision,
    other_decisions: list[tuple[str, AgentDecision]],
) -> str:
    """Build a Korean re-evaluation prompt for the debate round.

    Parameters
    ----------
    agent_label:
        Human-readable name of the agent being asked to re-evaluate
        (e.g. ``"Chart"``).
    agent_decision:
        The original decision this agent produced.
    other_decisions:
        ``(label, decision)`` pairs from the other two agents.
    """
    others_text = "\n".join(
        f"- {label} 에이전트: action={d.action}, confidence={d.confidence:.2f}, "
        f"reasoning=\"{d.reasoning}\""
        for label, d in other_decisions
    )

    prompt = (
        f"당신은 {agent_label} 분석 에이전트입니다.\n"
        f"이전 분석에서 당신은 다음과 같은 결론을 내렸습니다:\n"
        f"  action={agent_decision.action}, confidence={agent_decision.confidence:.2f}\n"
        f"  reasoning=\"{agent_decision.reasoning}\"\n"
        f"\n"
        f"그러나 다른 에이전트들은 다른 의견을 제시했습니다:\n"
        f"{others_text}\n"
        f"\n"
        f"다른 에이전트의 분석을 고려하여 기존 판단을 재평가해주세요.\n"
        f"의견을 유지하거나 수정할 수 있습니다.\n"
        f"반드시 JSON 형식으로 응답하세요."
    )
    return prompt
