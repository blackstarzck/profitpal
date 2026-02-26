"""Blackboard — thread-safe shared state holder for TradingContext per symbol."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from persistence.models import AgentDecision, TradingContext

logger = logging.getLogger(__name__)


class Blackboard:
    """Central shared-state store used by the committee orchestrator.

    Holds the latest ``TradingContext`` and agent decisions per symbol.
    All mutations are guarded by an ``asyncio.Lock`` for coroutine safety.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._contexts: dict[str, TradingContext] = {}
        self._decisions: dict[str, list[AgentDecision]] = {}

    # ------------------------------------------------------------------
    # Context management
    # ------------------------------------------------------------------

    async def update_context(self, symbol: str, **kwargs: Any) -> TradingContext:
        """Create or patch the ``TradingContext`` for *symbol*.

        On first call for a symbol, all required ``TradingContext`` fields
        must be supplied via *kwargs*.  Subsequent calls merge only the
        provided keys.
        """
        async with self._lock:
            existing = self._contexts.get(symbol)
            if existing is not None:
                updated = existing.model_copy(update=kwargs)
            else:
                updated = TradingContext(symbol=symbol, **kwargs)
            self._contexts[symbol] = updated
            logger.debug("Blackboard updated: %s price=%.2f", symbol, updated.current_price)
            return updated

    async def get_context(self, symbol: str) -> TradingContext | None:
        """Return the latest context for *symbol*, or ``None``."""
        async with self._lock:
            return self._contexts.get(symbol)

    async def get_all_symbols(self) -> list[str]:
        """Return all tracked symbols."""
        async with self._lock:
            return list(self._contexts.keys())

    # ------------------------------------------------------------------
    # Agent decision storage
    # ------------------------------------------------------------------

    async def store_decisions(self, symbol: str, decisions: list[AgentDecision]) -> None:
        """Store the latest round of agent decisions for *symbol*."""
        async with self._lock:
            self._decisions[symbol] = list(decisions)

    async def get_decisions(self, symbol: str) -> list[AgentDecision]:
        """Return stored agent decisions (empty list if none)."""
        async with self._lock:
            return list(self._decisions.get(symbol, []))
