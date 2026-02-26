"""Async wrapper around the synchronous *pyupbit* library.

Every blocking call is delegated to a thread via ``asyncio.to_thread()`` so the
event loop is never blocked.  429 (rate-limit) errors are handled with
exponential back-off (1 s → 2 s → 4 s → 8 s max).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pyupbit  # type: ignore[import-untyped]

from config.settings import Settings

logger = logging.getLogger(__name__)

# Exponential back-off parameters for 429 errors
_BACKOFF_BASE_S = 1.0
_BACKOFF_MAX_S = 8.0
_BACKOFF_MAX_RETRIES = 4


class UpbitRest:
    """Async façade for pyupbit REST calls.

    Parameters
    ----------
    settings : Settings
        Application settings (provides Upbit API keys).
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._upbit: pyupbit.Upbit | None = None

    # -- lazy auth client (only needed for order endpoints) -------------------

    def _get_upbit(self) -> pyupbit.Upbit:
        if self._upbit is None:
            self._upbit = pyupbit.Upbit(
                self._settings.UPBIT_ACCESS_KEY,
                self._settings.UPBIT_SECRET_KEY,
            )
        return self._upbit

    # -- public async API -----------------------------------------------------

    async def get_ohlcv_async(
        self,
        ticker: str,
        interval: str = "minute5",
        count: int = 20,
    ) -> list[dict[str, Any]]:
        """Fetch OHLCV candles for *ticker*.

        Returns a list of dicts with keys:
        ``open, high, low, close, volume, value`` (converted from DataFrame).
        """
        df = await self._call_with_backoff(
            pyupbit.get_ohlcv, ticker, interval=interval, count=count
        )
        if df is None or df.empty:
            return []
        df = df.reset_index()
        df.rename(columns={"index": "datetime"}, inplace=True)
        return df.to_dict(orient="records")  # type: ignore[return-value]

    async def get_current_price_async(self, ticker: str) -> float | None:
        """Return the last trade price for *ticker*."""
        price = await self._call_with_backoff(pyupbit.get_current_price, ticker)
        return float(price) if price is not None else None

    async def get_market_all_async(self) -> list[dict[str, Any]]:
        """Return all KRW-market tickers (for coin selection)."""
        markets = await self._call_with_backoff(pyupbit.get_tickers, fiat="KRW")
        if markets is None:
            return []
        # pyupbit.get_tickers returns a list of strings like ["KRW-BTC", …]
        return [{"market": m} for m in markets]

    async def get_orderbook_async(self, ticker: str) -> dict[str, Any] | None:
        """Return the order-book for *ticker*."""
        result = await self._call_with_backoff(pyupbit.get_orderbook, ticker)
        if result is None:
            return None
        # pyupbit returns a list; take the first element
        if isinstance(result, list) and len(result) > 0:
            orderbook: dict[str, Any] = result[0]
            return orderbook
        if isinstance(result, dict):
            return result
        return None

    async def buy_market_order(self, ticker: str, price: float) -> dict[str, Any] | None:
        """Place a market *buy* order (bid) for the given KRW amount."""
        upbit = self._get_upbit()
        result = await self._call_with_backoff(
            upbit.buy_market_order, ticker, price
        )
        return result  # type: ignore[return-value]

    async def sell_market_order(self, ticker: str, volume: float) -> dict[str, Any] | None:
        """Place a market *sell* order (ask) for the given coin volume."""
        upbit = self._get_upbit()
        result = await self._call_with_backoff(
            upbit.sell_market_order, ticker, volume
        )
        return result  # type: ignore[return-value]

    async def get_balance_async(self, ticker: str = "KRW") -> float:
        """Return the available balance for *ticker* (default KRW)."""
        upbit = self._get_upbit()
        balance = await self._call_with_backoff(upbit.get_balance, ticker)
        return float(balance) if balance is not None else 0.0

    # -- retry with exponential back-off --------------------------------------

    async def _call_with_backoff(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Run *func* in a thread with exponential back-off on 429 errors."""
        delay = _BACKOFF_BASE_S
        for attempt in range(_BACKOFF_MAX_RETRIES + 1):
            try:
                result = await asyncio.to_thread(func, *args, **kwargs)
                return result
            except Exception as exc:
                error_str = str(exc)
                # pyupbit raises generic exceptions; check for 429-like messages
                if "429" in error_str or "Too Many Requests" in error_str:
                    if attempt < _BACKOFF_MAX_RETRIES:
                        logger.warning(
                            "Upbit 429 on %s — backing off %.1fs (attempt %d/%d)",
                            func.__name__,
                            delay,
                            attempt + 1,
                            _BACKOFF_MAX_RETRIES,
                        )
                        await asyncio.sleep(delay)
                        delay = min(delay * 2, _BACKOFF_MAX_S)
                        continue
                logger.error("UpbitRest call %s failed: %s", func.__name__, exc)
                raise
        return None  # unreachable but keeps mypy happy
