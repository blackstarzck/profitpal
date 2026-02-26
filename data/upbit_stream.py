"""Real-time Upbit WebSocket stream for ticker data."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, Callable, Coroutine

import websockets
import websockets.exceptions

logger = logging.getLogger(__name__)

# Upbit WebSocket endpoint
WS_URI = "wss://api.upbit.com/websocket/v1"

# Reconnection parameters
RECONNECT_INTERVAL_S = 10
MAX_RECONNECT_RETRIES = 5


class UpbitStream:
    """WebSocket client that subscribes to Upbit ticker data.

    Parameters
    ----------
    codes : list[str]
        Market codes to subscribe, e.g. ``["KRW-BTC", "KRW-ETH"]``.
    on_ticker : async callback
        ``async def handler(data: dict) -> None`` invoked for each ticker
        message. Use this to update the Blackboard / TradingContext.
    """

    def __init__(
        self,
        codes: list[str],
        on_ticker: Callable[[dict[str, Any]], Coroutine[Any, Any, None]],
    ) -> None:
        self._codes = codes
        self._on_ticker = on_ticker
        self._ws: Any = None
        self._running = False
        self._retry_count = 0
        self._task: asyncio.Task[None] | None = None

    # -- public API -----------------------------------------------------------

    async def start(self) -> None:
        """Begin the WebSocket connection loop in a background task."""
        if self._running:
            logger.warning("UpbitStream already running")
            return
        self._running = True
        self._retry_count = 0
        self._task = asyncio.create_task(self._run_loop())
        logger.info("UpbitStream started for %d codes", len(self._codes))

    async def stop(self) -> None:
        """Gracefully close the stream."""
        self._running = False
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("UpbitStream stopped")

    def update_codes(self, codes: list[str]) -> None:
        """Update the subscription list. Takes effect on next reconnect."""
        self._codes = codes
        logger.info("UpbitStream codes updated: %s", codes)

    # -- internals ------------------------------------------------------------

    def _build_subscribe_message(self) -> str:
        """Build the JSON subscribe payload per Upbit spec."""
        ticket = str(uuid.uuid4())
        payload: list[dict[str, Any]] = [
            {"ticket": ticket},
            {"type": "ticker", "codes": self._codes},
            {"format": "SIMPLE"},
        ]
        return json.dumps(payload)

    async def _run_loop(self) -> None:
        """Main loop: connect → subscribe → read messages → reconnect."""
        while self._running:
            try:
                await self._connect_and_consume()
            except (
                websockets.exceptions.ConnectionClosedError,
                websockets.exceptions.ConnectionClosedOK,
                ConnectionError,
                OSError,
            ) as exc:
                if not self._running:
                    break
                self._retry_count += 1
                if self._retry_count > MAX_RECONNECT_RETRIES:
                    logger.error(
                        "UpbitStream max retries (%d) exceeded — giving up",
                        MAX_RECONNECT_RETRIES,
                    )
                    self._running = False
                    break
                logger.warning(
                    "UpbitStream disconnected (%s), retry %d/%d in %ds",
                    exc,
                    self._retry_count,
                    MAX_RECONNECT_RETRIES,
                    RECONNECT_INTERVAL_S,
                )
                await asyncio.sleep(RECONNECT_INTERVAL_S)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("UpbitStream unexpected error")
                if not self._running:
                    break
                self._retry_count += 1
                if self._retry_count > MAX_RECONNECT_RETRIES:
                    self._running = False
                    break
                await asyncio.sleep(RECONNECT_INTERVAL_S)

    async def _connect_and_consume(self) -> None:
        """Single connection lifecycle."""
        logger.info("UpbitStream connecting to %s …", WS_URI)
        async with websockets.connect(WS_URI, ping_interval=30) as ws:
            self._ws = ws
            self._retry_count = 0  # reset on successful connect
            logger.info("UpbitStream connected — subscribing to %s", self._codes)

            subscribe_msg = self._build_subscribe_message()
            await ws.send(subscribe_msg)

            async for raw_message in ws:
                if not self._running:
                    break
                try:
                    data = self._parse_message(raw_message)
                    if data is not None:
                        await self._on_ticker(data)
                except Exception:
                    logger.exception("UpbitStream error processing message")

        self._ws = None

    @staticmethod
    def _parse_message(raw: str | bytes) -> dict[str, Any] | None:
        """Parse incoming WebSocket message.

        Upbit sends binary (bytes) in SIMPLE format.  Returns the parsed
        dict or ``None`` if the message is not a ticker event.
        """
        if isinstance(raw, bytes):
            text = raw.decode("utf-8")
        else:
            text = raw

        try:
            data: dict[str, Any] = json.loads(text)
        except json.JSONDecodeError:
            logger.warning("UpbitStream received non-JSON message: %s", text[:200])
            return None

        # SIMPLE format uses "ty" for type
        if data.get("ty") != "ticker":
            return None

        return data
