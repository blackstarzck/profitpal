"""Async SQLite database manager using aiosqlite."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import aiosqlite

logger = logging.getLogger(__name__)

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"
_DB_PATH = Path("profitpal.db")


class Database:
    """Async database manager with a single persistent connection.

    Usage::

        async with Database() as db:
            rows = await db.fetch_all("SELECT * FROM trades WHERE symbol = ?", ("KRW-BTC",))
    """

    def __init__(self, db_path: str | Path = _DB_PATH) -> None:
        self._db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None

    # --- Async context manager ---

    async def __aenter__(self) -> Database:
        await self.init()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self.close()

    # --- Lifecycle ---

    async def init(self) -> None:
        """Open connection, enable WAL mode, and run schema migrations."""
        if self._conn is not None:
            return

        conn = await aiosqlite.connect(self._db_path)
        conn.row_factory = aiosqlite.Row

        # WAL mode is also set in schema.sql, but we ensure it here for
        # cases where the DB already exists and schema is not re-run.
        await conn.execute("PRAGMA journal_mode=WAL")

        # Run schema only when tables are missing (first run).
        cursor = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='trades'"
        )
        if await cursor.fetchone() is None:
            schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
            await conn.executescript(schema_sql)
            logger.info("Database schema initialized from %s", _SCHEMA_PATH)

        await conn.commit()
        self._conn = conn
        logger.info("Database connected: %s (WAL mode)", self._db_path)

    async def close(self) -> None:
        """Close the database connection gracefully."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            logger.info("Database connection closed")

    # --- Query helpers ---

    def _ensure_connected(self) -> aiosqlite.Connection:
        """Return the active connection or raise."""
        if self._conn is None:
            raise RuntimeError("Database is not connected. Call init() first.")
        return self._conn

    async def execute(
        self, sql: str, params: tuple[Any, ...] = ()
    ) -> aiosqlite.Cursor:
        """Execute a write query (INSERT/UPDATE/DELETE) and auto-commit."""
        conn = self._ensure_connected()
        cursor = await conn.execute(sql, params)
        await conn.commit()
        return cursor

    async def execute_many(
        self, sql: str, params_seq: list[tuple[Any, ...]]
    ) -> None:
        """Execute a query for each parameter set and commit once."""
        conn = self._ensure_connected()
        await conn.executemany(sql, params_seq)
        await conn.commit()

    async def fetch_one(
        self, sql: str, params: tuple[Any, ...] = ()
    ) -> dict[str, Any] | None:
        """Fetch a single row as a dict, or None if no result."""
        conn = self._ensure_connected()
        cursor = await conn.execute(sql, params)
        row = await cursor.fetchone()
        if row is None:
            return None
        return dict(row)

    async def fetch_all(
        self, sql: str, params: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        """Fetch all rows as a list of dicts."""
        conn = self._ensure_connected()
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def fetch_scalar(
        self, sql: str, params: tuple[Any, ...] = ()
    ) -> Any:
        """Fetch the first column of the first row, or None."""
        conn = self._ensure_connected()
        cursor = await conn.execute(sql, params)
        row = await cursor.fetchone()
        if row is None:
            return None
        return row[0]

    # --- Higher-level query helpers (routes & orchestrator) ---

    async def get_ledger(self) -> list[dict[str, Any]]:
        """Return all non-KRW ledger entries with positive balance."""
        return await self.fetch_all(
            "SELECT symbol, balance, avg_price, unrealized_pnl "
            "FROM ledger WHERE symbol != 'KRW' AND balance > 0"
        )

    async def get_cash_balance(self) -> float:
        """Return KRW cash balance from the ledger."""
        result = await self.fetch_scalar(
            "SELECT balance FROM ledger WHERE symbol = 'KRW'"
        )
        return float(result) if result is not None else 0.0

    async def get_trade_count(self) -> int:
        """Return total number of trade records."""
        result = await self.fetch_scalar("SELECT COUNT(*) FROM trades")
        return int(result) if result is not None else 0

    async def get_trades(
        self, limit: int = 20, offset: int = 0
    ) -> list[dict[str, Any]]:
        """Return trade records with pagination (newest first)."""
        return await self.fetch_all(
            "SELECT * FROM trades ORDER BY timestamp DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )

    async def save_agent_decisions(
        self, session_id: str, decisions: list[dict[str, Any]]
    ) -> None:
        """Persist analyst decisions from a committee session."""
        agent_roles = ["chart_analyst", "news_sentinel", "whale_watcher"]
        # Extract symbol from session_id format: {symbol}_{timestamp}_{uuid}
        symbol = session_id.rsplit("_", 2)[0]
        for role, d in zip(agent_roles, decisions):
            await self.execute(
                """
                INSERT INTO agent_decisions (
                    session_id, agent_role, symbol, action, confidence,
                    reasoning_summary
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    role,
                    symbol,
                    d.get("action", "hold"),
                    d.get("confidence", 0.0),
                    d.get("reasoning", ""),
                ),
            )

    async def save_decision(
        self, session_id: str, decision: dict[str, Any]
    ) -> None:
        """Persist the chairman's final decision."""
        symbol = session_id.rsplit("_", 2)[0]
        await self.execute(
            """
            INSERT INTO agent_decisions (
                session_id, agent_role, symbol, action, confidence,
                reasoning_summary
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                "chairman",
                symbol,
                decision.get("final_action", "hold"),
                decision.get("confidence", 0.0),
                decision.get("reasoning", ""),
            ),
        )
