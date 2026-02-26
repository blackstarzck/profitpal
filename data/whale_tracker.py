"""CryptoQuant API tracker for on-chain whale/exchange flow data."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from config.settings import Settings

logger = logging.getLogger(__name__)

CRYPTOQUANT_BASE = "https://api.cryptoquant.com/v1"
POLL_INTERVAL_S = 120  # 2-minute polling (conserve RPM)
RATE_LIMIT_RPM = 10  # Professional tier ~10-30 RPM, stay safe


class WhaleTracker:
    """Polls CryptoQuant API for exchange flow data and whale ratio.

    Parameters
    ----------
    settings : Settings
        Provides ``CRYPTOQUANT_API_KEY``.
    on_whale : async callback, optional
        ``async def handler(summary: str) -> None`` invoked with a summary
        string suitable for ``TradingContext.whale_activity``.
    """

    def __init__(
        self,
        settings: Settings,
        on_whale: Any | None = None,
    ) -> None:
        self._api_key = settings.CRYPTOQUANT_API_KEY
        self._on_whale = on_whale
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._client: httpx.AsyncClient | None = None
        self._last_summary: str = ""
        # Rate limiting: track request timestamps
        self._request_timestamps: list[float] = []

    # -- public ---------------------------------------------------------------

    @property
    def last_summary(self) -> str:
        """Most recently computed whale activity summary."""
        return self._last_summary

    async def start(self) -> None:
        """Start the polling loop."""
        if self._running:
            return
        if not self._api_key or self._api_key.startswith("your_"):
            logger.warning("WhaleTracker 비활성 — CRYPTOQUANT_API_KEY 미설정")
            return
        self._running = True
        self._client = httpx.AsyncClient(timeout=30.0)
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("WhaleTracker started (interval=%ds)", POLL_INTERVAL_S)

    async def stop(self) -> None:
        """Stop polling and release resources."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        logger.info("WhaleTracker stopped")

    async def fetch_exchange_flows(self, asset: str = "btc") -> dict[str, Any]:
        """Fetch exchange inflow/outflow/netflow from CryptoQuant.

        Returns a dict with keys: inflow, outflow, netflow (each a float).
        """
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)

        headers = {"Authorization": f"Bearer {self._api_key}"}
        result: dict[str, Any] = {"inflow": 0.0, "outflow": 0.0, "netflow": 0.0}

        for flow_type in ("inflow", "outflow", "netflow"):
            await self._enforce_rate_limit()
            url = f"{CRYPTOQUANT_BASE}/{asset}/exchange-flows/{flow_type}"
            params: dict[str, str | int] = {
                "exchange": "upbit",
                "window": "hour",
                "limit": 1,
            }
            try:
                resp = await self._client.get(url, headers=headers, params=params)
                resp.raise_for_status()
                data = resp.json()
                records = data.get("result", {}).get("data", [])
                if records:
                    result[flow_type] = records[0].get(flow_type, 0.0)
                self._record_request()
            except httpx.HTTPStatusError as exc:
                self._record_request()
                if exc.response.status_code in (401, 403):
                    logger.warning(
                        "CryptoQuant %d — API 키 무효 또는 플랜 부족. WhaleTracker 비활성화",
                        exc.response.status_code,
                    )
                    self._running = False
                    return result
                logger.error(
                    "CryptoQuant %s HTTP %d: %s",
                    flow_type,
                    exc.response.status_code,
                    exc,
                )
            except httpx.RequestError as exc:
                logger.error("CryptoQuant %s request error: %s", flow_type, exc)

        return result

    async def fetch_whale_ratio(self, asset: str = "btc") -> float:
        """Fetch the exchange whale ratio from CryptoQuant.

        Returns a float (0.0~1.0). Values > 0.5 indicate whale-dominated inflow.
        """
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)

        await self._enforce_rate_limit()
        headers = {"Authorization": f"Bearer {self._api_key}"}
        url = f"{CRYPTOQUANT_BASE}/{asset}/flow-indicator/exchange-whale-ratio"
        params: dict[str, str | int] = {"window": "hour", "limit": 1}

        try:
            resp = await self._client.get(url, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()
            records = data.get("result", {}).get("data", [])
            self._record_request()
            if records:
                return float(records[0].get("exchange_whale_ratio", 0.0))
        except httpx.HTTPStatusError as exc:
            self._record_request()
            if exc.response.status_code in (401, 403):
                logger.warning(
                    "CryptoQuant %d — API 키 무효 또는 플랜 부족. WhaleTracker 비활성화",
                    exc.response.status_code,
                )
                self._running = False
                return 0.0
            logger.error(
                "CryptoQuant whale-ratio HTTP %d: %s",
                exc.response.status_code,
                exc,
            )
        except httpx.RequestError as exc:
            logger.error("CryptoQuant whale-ratio request error: %s", exc)

        return 0.0

    def summarise_activity(
        self,
        flows: dict[str, Any],
        whale_ratio: float,
    ) -> str:
        """Build a human-readable whale activity summary.

        Focuses on exchange inflows (sell pressure) and outflows (accumulation).
        """
        inflow = flows.get("inflow", 0.0)
        outflow = flows.get("outflow", 0.0)
        netflow = flows.get("netflow", 0.0)

        if inflow == 0.0 and outflow == 0.0:
            return "고래 활동 없음"

        # Determine signal from netflow and whale ratio
        if netflow > 0 and whale_ratio > 0.5:
            signal = "매도 압력 (거래소 유입 우세 + 고래 비율 높음)"
        elif netflow > 0:
            signal = "매도 압력 (거래소 유입 우세)"
        elif netflow < 0 and whale_ratio < 0.3:
            signal = "매집 신호 (거래소 유출 우세 + 고래 비율 낮음)"
        elif netflow < 0:
            signal = "매집 신호 (거래소 유출 우세)"
        else:
            signal = "중립 (균형)"

        summary = (
            f"거래소 유입 {inflow:,.2f} / 유출 {outflow:,.2f} / "
            f"순흐름 {netflow:+,.2f} | "
            f"고래 비율 {whale_ratio:.2%} | "
            f"신호: {signal}"
        )
        return summary

    # -- rate limiting --------------------------------------------------------

    def _record_request(self) -> None:
        self._request_timestamps.append(time.time())

    async def _enforce_rate_limit(self) -> None:
        """Wait if necessary to stay within the paid-tier RPM limit."""
        now = time.time()
        window_start = now - 60.0
        # Prune old timestamps
        self._request_timestamps = [
            ts for ts in self._request_timestamps if ts > window_start
        ]
        if len(self._request_timestamps) >= RATE_LIMIT_RPM:
            oldest_in_window = self._request_timestamps[0]
            wait_s = 60.0 - (now - oldest_in_window)
            if wait_s > 0:
                logger.info("WhaleTracker rate limit — waiting %.1fs", wait_s)
                await asyncio.sleep(wait_s)

    # -- internals ------------------------------------------------------------

    async def _poll_loop(self) -> None:
        """Background polling loop."""
        while self._running:
            try:
                flows = await self.fetch_exchange_flows()
                whale_ratio = await self.fetch_whale_ratio()
                self._last_summary = self.summarise_activity(flows, whale_ratio)
                logger.debug("WhaleTracker summary: %s", self._last_summary)
                if self._on_whale is not None:
                    await self._on_whale(self._last_summary)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("WhaleTracker poll error")

            try:
                await asyncio.sleep(POLL_INTERVAL_S)
            except asyncio.CancelledError:
                break
