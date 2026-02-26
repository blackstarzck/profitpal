"""Chart Analyst agent — technical analysis specialist."""

from __future__ import annotations

import logging

from persistence.models import AgentDecision, TradingContext

from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "당신은 암호화폐 기술적 분석 전문가입니다.\n"
    "제공된 OHLCV 데이터와 기술 지표를 분석하여 매매 판단을 내립니다.\n"
    "\n"
    "분석 기준:\n"
    "1. RSI: 30 이하 과매도(매수 신호), 70 이상 과매수(매도 신호)\n"
    "2. EMA 교차: 단기 EMA가 장기 EMA를 상향 돌파하면 매수, 하향 돌파하면 매도\n"
    "3. 캔들 패턴: 최근 5봉의 가격 흐름과 거래량 변화 분석\n"
    "4. ATR: 변동성 수준으로 시장 활성도 판단\n"
    "\n"
    "반드시 JSON 형식으로 응답하세요.\n"
    "confidence는 0.0~1.0 사이 값으로, 확신이 높을수록 1.0에 가깝게 설정합니다.\n"
    "reasoning은 100자 이내 한국어로 핵심 근거를 요약합니다."
)


class ChartAnalyst(BaseAgent):
    """Analyses OHLCV, RSI, EMA crossover, candle patterns, and ATR."""

    system_prompt: str = _SYSTEM_PROMPT

    async def analyze(self, context: TradingContext) -> AgentDecision:
        contents = f"다음 시장 데이터를 분석해주세요:\n{context.model_dump_json()}"
        try:
            raw = await self._call_gemini(contents, response_schema=AgentDecision)
            decision = AgentDecision.model_validate_json(raw)
            logger.info(
                "[ChartAnalyst] %s → %s (%.2f)",
                context.symbol,
                decision.action,
                decision.confidence,
            )
            return decision
        except Exception as exc:
            logger.error("[ChartAnalyst] Gemini call failed: %s", exc)
            return self._fallback_decision(str(exc))
