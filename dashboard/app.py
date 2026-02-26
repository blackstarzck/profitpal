"""FastAPI application factory for the ProfitPal dashboard backend."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.websockets import WebSocketState

from committee.blackboard import Blackboard
from persistence.database import Database

from dashboard.routes import router

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections across multiple named channels.

    Implements the broadcast pattern: when data updates occur, push JSON
    messages to every client connected to the relevant channel.

    Channels:
        - ``ticker``: real-time price data
        - ``debate``: AI committee debate messages
        - ``decisions``: final trading decisions
    """

    CHANNELS = ("ticker", "debate", "decisions")

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = {
            ch: set() for ch in self.CHANNELS
        }
        self._lock = asyncio.Lock()

    async def connect(self, channel: str, websocket: WebSocket) -> None:
        """Accept a WebSocket handshake and register it to *channel*."""
        if channel not in self._connections:
            raise ValueError(f"Unknown channel: {channel!r}")
        await websocket.accept()
        async with self._lock:
            self._connections[channel].add(websocket)
        logger.info(
            "WS client connected to /%s (%d total)",
            channel,
            len(self._connections[channel]),
        )

    async def disconnect(self, channel: str, websocket: WebSocket) -> None:
        """Unregister a WebSocket from *channel*."""
        async with self._lock:
            self._connections[channel].discard(websocket)
        logger.info(
            "WS client disconnected from /%s (%d remaining)",
            channel,
            len(self._connections[channel]),
        )

    async def broadcast(self, channel: str, data: dict[str, Any]) -> None:
        """Send a JSON-serialized message to all clients on *channel*.

        Stale connections are silently pruned.
        """
        message = json.dumps(data, ensure_ascii=False, default=str)

        async with self._lock:
            clients = list(self._connections[channel])

        stale: list[WebSocket] = []
        for ws in clients:
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(message)
            except Exception:  # noqa: BLE001
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections[channel].discard(ws)

    @property
    def channel_counts(self) -> dict[str, int]:
        """Return the number of connected clients per channel."""
        return {ch: len(conns) for ch, conns in self._connections.items()}


def create_app(db: Database, blackboard: Blackboard) -> FastAPI:
    """Create and configure the FastAPI application.

    Parameters
    ----------
    db:
        Database instance for persistence queries (portfolio, history).
    blackboard:
        Shared Blackboard for real-time market data access.

    Returns
    -------
    FastAPI
        Fully configured application ready to be served by uvicorn.
    """
    app = FastAPI(
        title="ProfitPal Dashboard API",
        description="Real-time crypto trading dashboard backend",
        version="0.1.0",
    )

    # -- CORS: allow React dev server on Vite's default port --
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # -- Attach shared state --
    manager = WebSocketManager()
    app.state.db = db
    app.state.blackboard = blackboard
    app.state.ws_manager = manager

    # -- REST routes --
    app.include_router(router)

    # -- WebSocket endpoints ------------------------------------------------

    @app.websocket("/ws/ticker")
    async def ws_ticker(websocket: WebSocket) -> None:
        """Stream real-time price data from the Blackboard."""
        await manager.connect("ticker", websocket)
        try:
            while True:
                # Hold the connection open; the receive loop detects closure.
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            await manager.disconnect("ticker", websocket)

    @app.websocket("/ws/debate")
    async def ws_debate(websocket: WebSocket) -> None:
        """Stream AI committee debate messages in real-time."""
        await manager.connect("debate", websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            await manager.disconnect("debate", websocket)

    @app.websocket("/ws/decisions")
    async def ws_decisions(websocket: WebSocket) -> None:
        """Stream final trading decisions."""
        await manager.connect("decisions", websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            await manager.disconnect("decisions", websocket)

    return app
