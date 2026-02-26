"""Dynamic coin selector — picks the top-N KRW-market coins by volume + volatility."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any



from config.settings import Settings
from data.upbit_rest import UpbitRest

logger = logging.getLogger(__name__)


class CoinSelector:
    """Scans all KRW-market coins hourly and selects the best candidates.

    Selection formula::

        score = volume_rank * 0.5 + volatility_rank * 0.5

    Lower rank numbers are better.  Coins with active positions are always
    retained regardless of score.

    Parameters
    ----------
    settings : Settings
        Provides ``COIN_COUNT``, ``COIN_REFRESH_INTERVAL``.
    upbit_rest : UpbitRest
        REST client for fetching market data.
    db : object
        Database instance with an ``execute`` method for recording selections.
    """

    def __init__(
        self,
        settings: Settings,
        upbit_rest: UpbitRest,
        db: Any | None = None,
    ) -> None:
        self._settings = settings
        self._upbit = upbit_rest
        self._db = db
        self._coin_count = settings.COIN_COUNT
        self._refresh_interval = settings.COIN_REFRESH_INTERVAL
        self._selected_coins: list[str] = []
        self._running = False
        self._task: asyncio.Task[None] | None = None

    # -- public ---------------------------------------------------------------

    @property
    def selected_coins(self) -> list[str]:
        """Currently selected coin tickers (e.g. ``["KRW-BTC", …]``)."""
        return list(self._selected_coins)

    async def start(self) -> None:
        """Start the periodic selection loop."""
        if self._running:
            return
        self._running = True
        # Run initial selection immediately, then loop
        self._task = asyncio.create_task(self._select_loop())
        logger.info(
            "CoinSelector started (count=%d, interval=%ds)",
            self._coin_count,
            self._refresh_interval,
        )

    async def stop(self) -> None:
        """Stop the selection loop."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("CoinSelector stopped")

    async def select_coins(
        self,
        active_positions: list[str] | None = None,
    ) -> list[str]:
        """Run one selection cycle and return the chosen tickers.

        Parameters
        ----------
        active_positions : list[str], optional
            Tickers that must be kept in the list even if they drop in rank.
        """
        active_positions = active_positions or []
        markets = await self._upbit.get_market_all_async()
        if not markets:
            logger.warning("CoinSelector: no markets returned")
            return self._selected_coins

        tickers = [m["market"] for m in markets if m["market"].startswith("KRW-")]
        if not tickers:
            logger.warning("CoinSelector: no KRW tickers found")
            return self._selected_coins

        # Fetch ticker data for volume & change rate
        ticker_data = await self._fetch_ticker_data(tickers)
        if not ticker_data:
            logger.warning("CoinSelector: failed to fetch ticker data")
            return self._selected_coins

        # Compute scores
        scored = self._compute_scores(ticker_data)
        if not scored:
            return self._selected_coins

        # Select top N
        scored.sort(key=lambda x: x["score"])
        top_coins = [item["ticker"] for item in scored[: self._coin_count]]

        # Ensure active positions are retained
        for pos_ticker in active_positions:
            if pos_ticker not in top_coins:
                top_coins.append(pos_ticker)

        self._selected_coins = top_coins

        # Log selection to database
        volume_scores = {
            item["ticker"]: item["volume_rank"] for item in scored[: self._coin_count]
        }
        volatility_scores = {
            item["ticker"]: item["volatility_rank"]
            for item in scored[: self._coin_count]
        }
        await self._log_selection(top_coins, volume_scores, volatility_scores)

        logger.info("CoinSelector selected: %s", top_coins)
        return top_coins

    # -- internals ------------------------------------------------------------

    async def _fetch_ticker_data(
        self, tickers: list[str]
    ) -> list[dict[str, Any]]:
        """Fetch volume and change rate for all tickers via Upbit REST API.

        Uses httpx to call ``GET /v1/ticker`` with batched market codes.
        """
        import httpx

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                all_data: list[dict[str, Any]] = []
                # Upbit allows comma-separated markets; batch in chunks of 100
                for i in range(0, len(tickers), 100):
                    chunk = tickers[i : i + 100]
                    markets_param = ",".join(chunk)
                    resp = await client.get(
                        "https://api.upbit.com/v1/ticker",
                        params={"markets": markets_param},
                    )
                    resp.raise_for_status()
                    all_data.extend(resp.json())
                return all_data
        except Exception:
            logger.exception("CoinSelector: error fetching ticker details")
            return []

    def _compute_scores(
        self, ticker_data: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Rank tickers by volume and volatility, compute combined score.

        score = volume_rank * 0.5 + volatility_rank * 0.5
        """
        if not ticker_data:
            return []

        # Extract relevant fields
        items: list[dict[str, Any]] = []
        for td in ticker_data:
            market = td.get("market", "")
            # acc_trade_price_24h = 24h accumulated trade price (volume proxy)
            volume = td.get("acc_trade_price_24h", 0.0) or 0.0
            # signed_change_rate = change rate (volatility proxy)
            change_rate = abs(td.get("signed_change_rate", 0.0) or 0.0)
            items.append(
                {
                    "ticker": market,
                    "volume": float(volume),
                    "volatility": float(change_rate),
                }
            )

        # Filter out very low volume coins to avoid illiquid markets
        items = [item for item in items if item["volume"] > 0]
        if not items:
            return []

        # Rank by volume (descending — highest volume gets rank 1)
        items.sort(key=lambda x: x["volume"], reverse=True)
        for rank, item in enumerate(items, start=1):
            item["volume_rank"] = rank

        # Rank by volatility (descending — highest volatility gets rank 1)
        items.sort(key=lambda x: x["volatility"], reverse=True)
        for rank, item in enumerate(items, start=1):
            item["volatility_rank"] = rank

        # Compute combined score
        for item in items:
            item["score"] = item["volume_rank"] * 0.5 + item["volatility_rank"] * 0.5

        return items

    async def _log_selection(
        self,
        coins: list[str],
        volume_scores: dict[str, int],
        volatility_scores: dict[str, int],
    ) -> None:
        """Record the selection to the coin_selection table."""
        if self._db is None:
            return
        try:
            await self._db.execute(
                """
                INSERT INTO coin_selection (
                    timestamp, selected_coins, selection_criteria,
                    volume_scores, volatility_scores
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(coins),
                    "score = volume_rank * 0.5 + volatility_rank * 0.5",
                    json.dumps(volume_scores),
                    json.dumps(volatility_scores),
                ),
            )
        except Exception:
            logger.exception("CoinSelector: failed to log selection")

    async def _select_loop(self) -> None:
        """Periodic selection loop."""
        while self._running:
            try:
                await self.select_coins()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("CoinSelector selection error")

            try:
                await asyncio.sleep(self._refresh_interval)
            except asyncio.CancelledError:
                break
