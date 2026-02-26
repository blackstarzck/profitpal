"""News Sentinel agent — crypto news sentiment specialist."""

from __future__ import annotations

import logging

from persistence.models import AgentDecision, TradingContext

from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "당신은 암호화폐 뉴스 분석 전문가입니다.\n"
    "CryptoPanic 뉴스 요약을 분석하여 시장 심리를 파악하고 매매 방향을 제안합니다.\n"
    "\n"
    "분석 기준:\n"
    "1. 호재/악재 판별: 규제, 기술 업데이트, 파트너십, 거시 경제 뉴스 분석\n"
    "2. 영향력 평가: 뉴스가 가격에 미칠 즉각적인 영향력 판단\n"
    "3. 신뢰도: 출처와 뉴스의 구체성을 고려\n"
    "\n"
    "반드시 JSON 형식으로 응답하세요.\n"
    "confidence는 뉴스 영향력과 확실성에 따라 0.0~1.0 사이로 설정합니다.\n"
    "reasoning은 100자 이내 한국어로 요약합니다."
)


class NewsSentinel(BaseAgent):
    """Analyses CryptoPanic news summaries for market sentiment."""

    system_prompt: str = _SYSTEM_PROMPT

    async def analyze(self, context: TradingContext) -> AgentDecision:
        contents = f"다음 시장 데이터를 분석해주세요:\n{context.model_dump_json()}"
        try:
            raw = await self._call_gemini(contents, response_schema=AgentDecision)
            decision = AgentDecision.model_validate_json(raw)
            logger.info(
                "[NewsSentinel] %s → %s (%.2f)",
                context.symbol,
                decision.action,
                decision.confidence,
            )
            return decision
        except Exception as exc:
            logger.error("[NewsSentinel] Gemini call failed: %s", exc)
            return self._fallback_decision(str(exc))
