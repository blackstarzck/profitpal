"""Committee Orchestrator — coordinates analysts, debate, and chairman."""

from __future__ import annotations

import asyncio
import heapq
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from config.settings import Settings
from persistence.database import Database
from persistence.models import AgentDecision, ChairmanDecision, TradingContext

from agents.chart_analyst import ChartAnalyst
from agents.news_sentinel import NewsSentinel
from agents.whale_watcher import WhaleWatcher
from agents.chairman import Chairman

from committee.blackboard import Blackboard
from committee.voting import (
    RPMTracker,
    create_debate_prompt,
    should_debate,
)

logger = logging.getLogger(__name__)

_AGENT_LABELS = ["Chart", "News", "Whale"]
_AGENT_IDS = ["chart_analyst", "news_sentinel", "whale_watcher"]

# Trigger thresholds (§4.1 of system-architecture.md)
_PRICE_CHANGE_THRESHOLD = 0.02   # ±2 %
_VOLUME_SURGE_MULTIPLE = 3.0     # 3× average
_PERIODIC_INTERVAL_SEC = 300     # 5 minutes


# ---------------------------------------------------------------------------
# Priority queue item
# ---------------------------------------------------------------------------


@dataclass(order=True)
class _PriorityItem:
    """Wrapper so symbols can be ordered in a min-heap (negate for max-first)."""

    priority: float
    symbol: str = field(compare=False)
    context: TradingContext = field(compare=False, repr=False)


def _compute_priority(context: TradingContext) -> float:
    """Higher is more urgent.  ``ATR * 0.6 + volume_change * 0.4``."""
    atr_norm = context.atr_14 / max(context.current_price, 1.0)  # normalise
    vol_change = abs(context.change_rate_1h)
    return atr_norm * 0.6 + vol_change * 0.4


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class CommitteeOrchestrator:
    """Runs the full analyst → (debate) → chairman pipeline for each coin.

    Respects Gemini's 15 RPM limit via ``RPMTracker`` and processes coins
    sequentially through a priority queue.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        database: Database | None = None,
        blackboard: Blackboard | None = None,
        ws_manager: Any = None,
    ) -> None:
        self._settings = settings or Settings()
        self._db = database
        self.blackboard = blackboard or Blackboard()
        self._rpm = RPMTracker()

        # Agents (shared across all sessions — stateless per call)
        self._chart = ChartAnalyst(self._settings)
        self._news = NewsSentinel(self._settings)
        self._whale = WhaleWatcher(self._settings)
        self._chairman = Chairman(self._settings)

        # WebSocket manager for live debate feed (injected from main)
        self._ws_manager = ws_manager

        # Book-keeping for periodic triggers
        self._last_run: dict[str, float] = {}

    # ------------------------------------------------------------------
    # WebSocket broadcast helpers
    # ------------------------------------------------------------------

    async def _broadcast_debate(self, agent_id: str, message: str) -> None:
        """Broadcast a debate message to connected frontend clients."""
        if self._ws_manager is None:
            return
        payload = {
            "id": uuid.uuid4().hex[:12],
            "agent": agent_id,
            "message": message,
            "timestamp": int(time.time() * 1000),
        }
        try:
            await self._ws_manager.broadcast("debate", payload)
        except Exception:
            logger.debug("Debate broadcast failed (no clients?)")

    async def _broadcast_decision(self, symbol: str, decision: ChairmanDecision) -> None:
        """Broadcast a chairman decision to connected frontend clients."""
        if self._ws_manager is None:
            return
        payload = {
            "finalAction": decision.final_action,
            "confidence": decision.confidence,
            "symbol": symbol,
            "entryPrice": decision.entry_price,
            "stopLoss": decision.stop_loss_price,
            "takeProfit": decision.take_profit_price,
            "reasoning": decision.reasoning,
        }
        try:
            await self._ws_manager.broadcast("decisions", payload)
        except Exception:
            logger.debug("Decision broadcast failed (no clients?)")

    # ------------------------------------------------------------------
    # Trigger evaluation
    # ------------------------------------------------------------------

    def should_trigger(self, context: TradingContext) -> bool:
        """Decide whether this symbol needs a committee session *now*."""
        symbol = context.symbol

        # 1. ±2 % price change in last hour
        if abs(context.change_rate_1h) >= _PRICE_CHANGE_THRESHOLD:
            return True

        # 2. 3× volume surge (caller must set volume_24h relative to avg)
        #    — simplified: treat change_rate as proxy when volume data absent
        if context.volume_24h > 0 and context.change_rate_1h != 0:
            # volume surge detected externally; trust the flag
            pass

        # 3. Whale alert present
        if context.whale_activity:
            return True

        # 4. 5-minute periodic scan
        now = time.monotonic()
        last = self._last_run.get(symbol, 0.0)
        if now - last >= _PERIODIC_INTERVAL_SEC:
            return True

        return False

    # ------------------------------------------------------------------
    # Single-symbol committee session
    # ------------------------------------------------------------------

    async def run_committee(self, context: TradingContext) -> ChairmanDecision:
        """Execute the full committee pipeline for one symbol.

        Steps:
            1. Three analysts via ``asyncio.gather``.
            2. Optional debate round if 2+ disagree.
            3. Chairman final decision.
        """
        symbol = context.symbol
        session_id = self._make_session_id(symbol)
        logger.info("=== Committee session %s ===", session_id)

        # ---- Step 1: parallel analyst calls (3 RPM) ----
        await self._rpm.wait_if_needed(3)
        self._rpm.record(3)

        decisions = await asyncio.gather(
            self._chart.analyze(context),
            self._news.analyze(context),
            self._whale.analyze(context),
            return_exceptions=True,
        )

        # Replace exceptions with fallback decisions
        agent_decisions: list[AgentDecision] = []
        agents = [self._chart, self._news, self._whale]
        for i, result in enumerate(decisions):
            if isinstance(result, BaseException):
                logger.error("[%s] raised %s", _AGENT_LABELS[i], result)
                agent_decisions.append(agents[i]._fallback_decision(str(result)))
            else:
                agent_decisions.append(result)

        # Store on blackboard
        await self.blackboard.store_decisions(symbol, agent_decisions)

        # Broadcast initial analyst opinions to frontend
        for agent_id, ad in zip(_AGENT_IDS, agent_decisions):
            await self._broadcast_debate(
                agent_id,
                f"[{symbol}] {ad.action.upper()} (확신도 {ad.confidence:.0%}) — {ad.reasoning}",
            )

        # ---- Step 2: optional debate round ----
        if should_debate(agent_decisions):
            logger.info("[Debate] Disagreement detected — initiating debate round")
            agent_decisions = await self._run_debate(context, agent_decisions)
            await self.blackboard.store_decisions(symbol, agent_decisions)
            # Broadcast revised opinions after debate
            for agent_id, ad in zip(_AGENT_IDS, agent_decisions):
                await self._broadcast_debate(
                    agent_id,
                    f"[재평가] [{symbol}] {ad.action.upper()} (확신도 {ad.confidence:.0%}) — {ad.reasoning}",
                )

        # ---- Step 3: chairman decision (1 RPM) ----
        await self._rpm.wait_if_needed(1)
        self._rpm.record(1)

        chairman_decision = await self._chairman.decide(context, agent_decisions)

        # Broadcast chairman's final decision to frontend
        await self._broadcast_debate(
            "chairman",
            f"[최종결정] [{symbol}] {chairman_decision.final_action.upper()} "
            f"(확신도 {chairman_decision.confidence:.0%}) — {chairman_decision.reasoning}",
        )
        await self._broadcast_decision(symbol, chairman_decision)

        # ---- Persist ----
        self._last_run[symbol] = time.monotonic()
        if self._db is not None:
            await self._db.save_agent_decisions(
                session_id,
                [d.model_dump() for d in agent_decisions],
            )
            await self._db.save_decision(
                session_id,
                chairman_decision.model_dump(),
            )

        return chairman_decision

    # ------------------------------------------------------------------
    # Debate round
    # ------------------------------------------------------------------

    async def _run_debate(
        self,
        context: TradingContext,
        original_decisions: list[AgentDecision],
    ) -> list[AgentDecision]:
        """Ask each agent to re-evaluate given others' reasoning.

        Costs 3 additional RPM calls.
        """
        await self._rpm.wait_if_needed(3)
        self._rpm.record(3)

        agents = [self._chart, self._news, self._whale]
        tasks = []

        for i, (agent, label) in enumerate(zip(agents, _AGENT_LABELS)):
            others = [
                (_AGENT_LABELS[j], original_decisions[j])
                for j in range(len(original_decisions))
                if j != i
            ]
            debate_prompt = create_debate_prompt(label, original_decisions[i], others)

            # Build full prompt with market context
            full_prompt = (
                f"{debate_prompt}\n\n"
                f"현재 시장 데이터:\n{context.model_dump_json()}"
            )
            tasks.append(self._debate_single(agent, full_prompt))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        revised: list[AgentDecision] = []
        for i, result in enumerate(results):
            if isinstance(result, BaseException):
                logger.error("[Debate/%s] failed: %s", _AGENT_LABELS[i], result)
                revised.append(original_decisions[i])  # keep original on failure
            else:
                revised.append(result)

        return revised

    async def _debate_single(self, agent: ChartAnalyst | NewsSentinel | WhaleWatcher, prompt: str) -> AgentDecision:
        """Run a single debate call for one agent."""
        try:
            raw = await agent._call_gemini(prompt, response_schema=AgentDecision)
            return AgentDecision.model_validate_json(raw)
        except Exception as exc:
            raise RuntimeError(f"Debate call failed: {exc}") from exc

    # ------------------------------------------------------------------
    # Priority queue processing
    # ------------------------------------------------------------------

    async def process_queue(self, symbols: list[str] | None = None) -> list[ChairmanDecision]:
        """Evaluate all tracked symbols by priority, running committees sequentially.

        Parameters
        ----------
        symbols:
            If supplied, only consider these symbols.  Otherwise scan all
            symbols on the blackboard.
        """
        active_symbols: list[str] = symbols if symbols is not None else await self.blackboard.get_all_symbols()

        heap: list[_PriorityItem] = []
        for sym in active_symbols:
            ctx = await self.blackboard.get_context(sym)
            if ctx is None:
                continue
            if not self.should_trigger(ctx):
                continue
            priority = _compute_priority(ctx)
            heapq.heappush(heap, _PriorityItem(priority=-priority, symbol=sym, context=ctx))

        results: list[ChairmanDecision] = []
        while heap:
            item = heapq.heappop(heap)
            try:
                decision = await self.run_committee(item.context)
                results.append(decision)
            except Exception as exc:
                logger.error("Committee for %s crashed: %s", item.symbol, exc)

        return results

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_session_id(symbol: str) -> str:
        """Generate a session ID: ``{symbol}_{timestamp}_{uuid4[:8]}``."""
        ts = time.strftime("%Y%m%d%H%M%S")
        short_uuid = uuid.uuid4().hex[:8]
        return f"{symbol}_{ts}_{short_uuid}"
