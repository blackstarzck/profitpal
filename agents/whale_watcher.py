"""Whale Watcher agent — on-chain / large-wallet activity specialist."""

from __future__ import annotations

import logging

from persistence.models import AgentDecision, TradingContext

from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "당신은 온체인 데이터 및 고래 활동 분석 전문가입니다.\n"
    "대규모 자금 이동과 거래소 입출금 패턴을 분석합니다.\n"
    "\n"
    "분석 기준:\n"
    "1. 거래소 유입: 대량 입금은 잠재적 매도 압력(매도 신호)\n"
    "2. 거래소 유출: 대량 출금은 보유 의지(매수 신호)\n"
    "3. 고래 지갑 이동: 지갑 간 대량 이동은 세력의 포지션 구축 가능성\n"
    "4. 업비트 호가창: $100K 이상 거래가 적을 경우 호가창 두께와 체결 강도 분석\n"
    "\n"
    "반드시 JSON 형식으로 응답하세요.\n"
    "confidence는 자금 규모와 패턴의 명확성에 따라 설정합니다.\n"
    "reasoning은 100자 이내 한국어로 요약합니다."
)


class WhaleWatcher(BaseAgent):
    """Analyses whale activity and large on-chain fund movements."""

    system_prompt: str = _SYSTEM_PROMPT

    async def analyze(self, context: TradingContext) -> AgentDecision:
        contents = f"다음 시장 데이터를 분석해주세요:\n{context.model_dump_json()}"
        try:
            raw = await self._call_gemini(contents, response_schema=AgentDecision)
            decision = AgentDecision.model_validate_json(raw)
            logger.info(
                "[WhaleWatcher] %s → %s (%.2f)",
                context.symbol,
                decision.action,
                decision.confidence,
            )
            return decision
        except Exception as exc:
            logger.error("[WhaleWatcher] Gemini call failed: %s", exc)
            return self._fallback_decision(str(exc))
