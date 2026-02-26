"""ATR-based risk manager — stop-loss, take-profit, and position sizing."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from config.settings import Settings
from data.upbit_rest import UpbitRest

logger = logging.getLogger(__name__)

# Check interval for open positions (seconds)
POSITION_CHECK_INTERVAL_S = 30


class RiskManager:
    """Manages stop-loss, take-profit, and position sizing using ATR.

    Rules
    -----
    - Stop loss  = entry_price - (ATR × 1.5)
    - Take profit = entry_price + (ATR × 2.0)
    - Max position = 20% of total capital (``MAX_POSITION_PCT``)
    - ATR period = 14 on 5-minute candles

    Parameters
    ----------
    settings : Settings
        Provides ``ATR_PERIOD``, ``MAX_POSITION_PCT``, ``INITIAL_CAPITAL``.
    upbit_rest : UpbitRest
        REST client for fetching candle data and current prices.
    executor : object
        ``OrderExecutor`` instance — used to trigger sells when stop/take hit.
    db : object
        Database instance for reading positions.
    """

    def __init__(
        self,
        settings: Settings,
        upbit_rest: UpbitRest,
        executor: Any,
        db: Any,
    ) -> None:
        self._settings = settings
        self._upbit = upbit_rest
        self._executor = executor
        self._db = db
        self._atr_period = settings.ATR_PERIOD
        self._max_position_pct = settings.MAX_POSITION_PCT
        self._initial_capital = settings.INITIAL_CAPITAL
        self._running = False
        self._task: asyncio.Task[None] | None = None
        # Cache ATR values: symbol -> atr
        self._atr_cache: dict[str, float] = {}

    # -- public API -----------------------------------------------------------

    async def start(self) -> None:
        """Start the periodic position-check loop."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._check_loop())
        logger.info("RiskManager started (check interval=%ds)", POSITION_CHECK_INTERVAL_S)

    async def stop(self) -> None:
        """Stop the check loop."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("RiskManager stopped")

    async def calculate_atr(self, symbol: str) -> float:
        """Calculate ATR(14) on 5-minute candles for *symbol*.

        ATR = Simple Moving Average of True Range over ``atr_period`` candles.

        True Range = max(
            high - low,
            abs(high - previous_close),
            abs(low - previous_close),
        )
        """
        count = self._atr_period + 1  # need one extra for previous close
        candles = await self._upbit.get_ohlcv_async(
            symbol, interval="minute5", count=count
        )
        if len(candles) < 2:
            logger.warning("Not enough candles for ATR(%d) on %s", self._atr_period, symbol)
            return 0.0

        true_ranges: list[float] = []
        for i in range(1, len(candles)):
            high = float(candles[i].get("high", 0))
            low = float(candles[i].get("low", 0))
            prev_close = float(candles[i - 1].get("close", 0))

            tr = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close),
            )
            true_ranges.append(tr)

        if not true_ranges:
            return 0.0

        # Use the last `atr_period` values
        tr_window = true_ranges[-self._atr_period :]
        atr = sum(tr_window) / len(tr_window)
        self._atr_cache[symbol] = atr
        return atr

    def compute_stop_loss(self, entry_price: float, atr: float) -> float:
        """Stop-loss = entry_price - (ATR × 1.5)."""
        return entry_price - (atr * 1.5)

    def compute_take_profit(self, entry_price: float, atr: float) -> float:
        """Take-profit = entry_price + (ATR × 2.0)."""
        return entry_price + (atr * 2.0)

    def compute_position_size(self, total_capital: float) -> float:
        """Max KRW to allocate to a single position."""
        return total_capital * self._max_position_pct

    async def check_positions(self) -> list[dict[str, Any]]:
        """Check all open positions against stop-loss and take-profit levels.

        Returns a list of triggered actions (sells executed).
        """
        positions = await self._get_open_positions()
        if not positions:
            return []

        triggered: list[dict[str, Any]] = []

        for pos in positions:
            symbol = pos["symbol"]
            balance = pos["balance"]
            avg_price = pos["avg_price"]

            if balance <= 0 or avg_price <= 0:
                continue

            # Get current price
            current_price = await self._upbit.get_current_price_async(symbol)
            if current_price is None:
                logger.warning("RiskManager: could not fetch price for %s", symbol)
                continue

            # Calculate ATR
            atr = await self.calculate_atr(symbol)
            if atr <= 0:
                logger.warning("RiskManager: ATR=0 for %s, skipping", symbol)
                continue

            stop_loss = self.compute_stop_loss(avg_price, atr)
            take_profit = self.compute_take_profit(avg_price, atr)

            logger.debug(
                "RiskManager %s: price=%.2f avg=%.2f ATR=%.2f SL=%.2f TP=%.2f",
                symbol,
                current_price,
                avg_price,
                atr,
                stop_loss,
                take_profit,
            )

            # Check stop-loss
            if current_price <= stop_loss:
                logger.warning(
                    "STOP-LOSS triggered for %s: price=%.2f <= SL=%.2f",
                    symbol,
                    current_price,
                    stop_loss,
                )
                result = await self._executor.sell(
                    symbol=symbol,
                    price=current_price,
                    session_id=f"risk-sl-{symbol}",
                    reason=f"손절: 가격 {current_price:.0f} <= SL {stop_loss:.0f}",
                )
                if result:
                    result["trigger"] = "stop_loss"
                    result["stop_loss"] = stop_loss
                    result["atr"] = atr
                    triggered.append(result)

            # Check take-profit
            elif current_price >= take_profit:
                logger.info(
                    "TAKE-PROFIT triggered for %s: price=%.2f >= TP=%.2f",
                    symbol,
                    current_price,
                    take_profit,
                )
                result = await self._executor.sell(
                    symbol=symbol,
                    price=current_price,
                    session_id=f"risk-tp-{symbol}",
                    reason=f"익절: 가격 {current_price:.0f} >= TP {take_profit:.0f}",
                )
                if result:
                    result["trigger"] = "take_profit"
                    result["take_profit"] = take_profit
                    result["atr"] = atr
                    triggered.append(result)

        return triggered

    # -- internals ------------------------------------------------------------

    async def _get_open_positions(self) -> list[dict[str, Any]]:
        """Fetch open positions from the ledger."""
        rows = await self._db.fetch_all(
            "SELECT symbol, balance, avg_price FROM ledger "
            "WHERE symbol != 'KRW' AND balance > 0"
        )
        return [dict(r) for r in rows] if rows else []

    async def _check_loop(self) -> None:
        """Periodic loop that checks positions against stop/take-profit."""
        while self._running:
            try:
                triggered = await self.check_positions()
                if triggered:
                    logger.info(
                        "RiskManager: %d position(s) triggered", len(triggered)
                    )
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("RiskManager check error")

            try:
                await asyncio.sleep(POSITION_CHECK_INTERVAL_S)
            except asyncio.CancelledError:
                break
