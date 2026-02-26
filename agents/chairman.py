"""Chairman agent — final decision-maker that synthesises all analyst opinions."""

from __future__ import annotations

import logging

from config.settings import Settings
from persistence.models import AgentDecision, ChairmanDecision, TradingContext

from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "당신은 투자 위원회 의장입니다.\n"
    "차트 분석, 뉴스 분석, 고래 모니터링 에이전트의 의견을 종합하여 최종 결정을 내립니다.\n"
    "\n"
    "의사결정 원칙:\n"
    "1. 가중 합의: 각 에이전트의 confidence를 고려하여 가중치 부여\n"
    "2. 리스크 관리: 의견이 엇갈릴 경우 보수적으로 접근(hold 권장)\n"
    "3. 손절/익절가 설정: ATR과 현재가를 기준으로 합리적인 가격 제시\n"
    "4. 비중 조절: 확신도에 따라 자산의 최대 20% 이내에서 비중 결정\n"
    "\n"
    "반드시 JSON 형식으로 응답하세요.\n"
    "dissenting_opinions에는 채택되지 않은 소수 의견의 핵심을 포함합니다."
)


class Chairman(BaseAgent):
    """Synthesises three analyst decisions into a final ``ChairmanDecision``."""

    system_prompt: str = _SYSTEM_PROMPT

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__(settings)

    # Override: the chairman needs analyst decisions as well as context.
    async def analyze(self, context: TradingContext) -> AgentDecision:  # type: ignore[override]
        """Not used directly — call ``decide()`` instead."""
        raise NotImplementedError("Use Chairman.decide() with agent decisions")

    async def decide(
        self,
        context: TradingContext,
        agent_decisions: list[AgentDecision],
    ) -> ChairmanDecision:
        """Produce the final committee decision.

        Parameters
        ----------
        context:
            Current market state from the blackboard.
        agent_decisions:
            The three analyst opinions (ChartAnalyst, NewsSentinel, WhaleWatcher).
        """
        agent_labels = ["Chart", "News", "Whale"]
        agents_payload = [
            {
                "agent": label,
                "action": d.action,
                "confidence": d.confidence,
                "reasoning": d.reasoning,
                "key_indicators": d.key_indicators,
            }
            for label, d in zip(agent_labels, agent_decisions)
        ]

        input_json = {
            "agents": agents_payload,
            "context": {
                "symbol": context.symbol,
                "current_price": context.current_price,
                "atr_14": context.atr_14,
                "rsi": context.rsi,
                "ema_short": context.ema_short,
                "ema_long": context.ema_long,
                "volume_24h": context.volume_24h,
                "current_position": context.current_position,
            },
        }

        import json

        contents = f"다음 에이전트 의견과 시장 데이터를 종합하여 최종 결정을 내려주세요:\n{json.dumps(input_json, ensure_ascii=False)}"

        try:
            raw = await self._call_gemini(contents, response_schema=ChairmanDecision)
            decision = ChairmanDecision.model_validate_json(raw)
            logger.info(
                "[Chairman] %s → %s (%.2f) size=%.1f%%",
                context.symbol,
                decision.final_action,
                decision.confidence,
                decision.position_size_pct * 100,
            )
            return decision
        except Exception as exc:
            logger.error("[Chairman] Gemini call failed: %s", exc)
            return ChairmanDecision(
                final_action="hold",
                confidence=0.0,
                entry_price=None,
                stop_loss_price=None,
                take_profit_price=None,
                position_size_pct=0.0,
                reasoning=f"의장 분석 실패: {exc}",
                dissenting_opinions=[],
            )
