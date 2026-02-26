"""Order executor — paper-trading ledger or live Upbit orders."""

from __future__ import annotations

import asyncio
import logging

from datetime import datetime, timezone
from typing import Any, Literal

from config.settings import Settings
from data.upbit_rest import UpbitRest

logger = logging.getLogger(__name__)

# Upbit trading fee (0.05% for KRW markets)
UPBIT_FEE_RATE = 0.0005


class OrderExecutor:
    """Executes market orders in paper or live mode.

    Paper mode updates the SQLite ledger (virtual wallet).
    Live mode delegates to pyupbit via :class:`UpbitRest`.

    Parameters
    ----------
    settings : Settings
        Provides ``TRADING_MODE``, ``INITIAL_CAPITAL``, ``MAX_POSITION_PCT``.
    upbit_rest : UpbitRest
        REST client for live-mode order placement.
    db : object
        Database instance with ``execute`` / ``fetch_one`` / ``fetch_all``
        methods (aiosqlite-backed).
    """

    def __init__(
        self,
        settings: Settings,
        upbit_rest: UpbitRest,
        db: Any,
    ) -> None:
        self._settings = settings
        self._upbit = upbit_rest
        self._db = db
        self._mode: Literal["paper", "live"] = settings.TRADING_MODE
        self._initial_capital = settings.INITIAL_CAPITAL
        self._max_position_pct = settings.MAX_POSITION_PCT

    # -- public API -----------------------------------------------------------

    @property
    def mode(self) -> str:
        return self._mode

    async def buy(
        self,
        symbol: str,
        price: float,
        session_id: str,
        reason: str = "",
    ) -> dict[str, Any] | None:
        """Execute a market buy order.

        Parameters
        ----------
        symbol : str
            Upbit market code, e.g. ``"KRW-BTC"``.
        price : float
            Current market price (used for amount calculation).
        session_id : str
            Committee session ID for traceability.
        reason : str
            Human-readable reason for the trade.

        Returns
        -------
        dict or None
            Trade record dict on success, ``None`` on failure.
        """
        # Calculate position size
        available_krw = await self._get_krw_balance()
        max_spend = available_krw * self._max_position_pct

        if max_spend < 5000:  # Upbit minimum order is 5,000 KRW
            logger.warning(
                "Buy %s skipped — insufficient funds (available=%.0f KRW)",
                symbol,
                available_krw,
            )
            return None

        spend_krw = max_spend
        fee = spend_krw * UPBIT_FEE_RATE
        net_spend = spend_krw - fee
        amount = net_spend / price

        if self._mode == "paper":
            return await self._paper_buy(symbol, price, amount, fee, spend_krw, session_id)
        else:
            return await self._live_buy(symbol, spend_krw, price, session_id)

    async def sell(
        self,
        symbol: str,
        price: float,
        session_id: str,
        reason: str = "",
    ) -> dict[str, Any] | None:
        """Execute a market sell order (full position).

        Parameters
        ----------
        symbol : str
            Upbit market code.
        price : float
            Current market price.
        session_id : str
            Committee session ID.
        reason : str
            Human-readable reason.

        Returns
        -------
        dict or None
            Trade record dict on success, ``None`` on failure.
        """
        position = await self._get_position(symbol)
        if position is None or position.get("balance", 0) <= 0:
            logger.warning("Sell %s skipped — no position", symbol)
            return None

        amount = position["balance"]
        avg_price = position.get("avg_price", 0.0)

        if self._mode == "paper":
            return await self._paper_sell(
                symbol, price, amount, avg_price, session_id
            )
        else:
            return await self._live_sell(symbol, amount, price, avg_price, session_id)

    async def get_positions(self) -> list[dict[str, Any]]:
        """Return all open positions (non-KRW ledger entries with balance > 0)."""
        rows = await self._db.fetch_all(
            "SELECT symbol, balance, avg_price, unrealized_pnl "
            "FROM ledger WHERE symbol != 'KRW' AND balance > 0"
        )
        return [dict(r) for r in rows] if rows else []

    # -- paper trading --------------------------------------------------------

    async def _paper_buy(
        self,
        symbol: str,
        price: float,
        amount: float,
        fee: float,
        spend_krw: float,
        session_id: str,
    ) -> dict[str, Any]:
        """Record a paper buy: deduct KRW, create/update position."""
        # Deduct KRW
        await self._db.execute(
            "UPDATE ledger SET balance = balance - ? WHERE symbol = 'KRW'",
            (spend_krw,),
        )

        # Upsert position
        existing = await self._get_position(symbol)
        if existing and existing["balance"] > 0:
            # Average up
            old_balance = existing["balance"]
            old_avg = existing["avg_price"]
            new_balance = old_balance + amount
            new_avg = ((old_avg * old_balance) + (price * amount)) / new_balance
            await self._db.execute(
                "UPDATE ledger SET balance = ?, avg_price = ? WHERE symbol = ?",
                (new_balance, new_avg, symbol),
            )
        else:
            await self._db.execute(
                "INSERT INTO ledger (symbol, balance, avg_price) VALUES (?, ?, ?)",
                (symbol, amount, price),
            )

        # Record trade
        trade = await self._record_trade(
            symbol=symbol,
            side="buy",
            price=price,
            amount=amount,
            fee=fee,
            pnl=0.0,
            session_id=session_id,
        )
        logger.info(
            "[PAPER] BUY %s | price=%.2f | amount=%.8f | spend=%.0f KRW",
            symbol,
            price,
            amount,
            spend_krw,
        )
        return trade

    async def _paper_sell(
        self,
        symbol: str,
        price: float,
        amount: float,
        avg_price: float,
        session_id: str,
    ) -> dict[str, Any]:
        """Record a paper sell: add KRW, clear position."""
        gross_krw = price * amount
        fee = gross_krw * UPBIT_FEE_RATE
        net_krw = gross_krw - fee
        pnl = (price - avg_price) * amount - fee

        # Credit KRW
        await self._db.execute(
            "UPDATE ledger SET balance = balance + ? WHERE symbol = 'KRW'",
            (net_krw,),
        )

        # Clear position
        await self._db.execute(
            "UPDATE ledger SET balance = 0.0, avg_price = 0.0, unrealized_pnl = 0.0 "
            "WHERE symbol = ?",
            (symbol,),
        )

        trade = await self._record_trade(
            symbol=symbol,
            side="sell",
            price=price,
            amount=amount,
            fee=fee,
            pnl=pnl,
            session_id=session_id,
        )
        logger.info(
            "[PAPER] SELL %s | price=%.2f | amount=%.8f | pnl=%.0f KRW",
            symbol,
            price,
            amount,
            pnl,
        )
        return trade

    # -- live trading ---------------------------------------------------------

    async def _live_buy(
        self,
        symbol: str,
        spend_krw: float,
        price: float,
        session_id: str,
    ) -> dict[str, Any] | None:
        """Execute a live market buy via Upbit."""
        result = await self._upbit.buy_market_order(symbol, spend_krw)
        if result is None:
            logger.error("Live BUY %s failed — no response", symbol)
            return None

        fee = spend_krw * UPBIT_FEE_RATE
        amount = (spend_krw - fee) / price  # approximate

        trade = await self._record_trade(
            symbol=symbol,
            side="buy",
            price=price,
            amount=amount,
            fee=fee,
            pnl=0.0,
            session_id=session_id,
        )
        logger.info("[LIVE] BUY %s | ~price=%.2f | spend=%.0f KRW", symbol, price, spend_krw)
        return trade

    async def _live_sell(
        self,
        symbol: str,
        amount: float,
        price: float,
        avg_price: float,
        session_id: str,
    ) -> dict[str, Any] | None:
        """Execute a live market sell via Upbit."""
        result = await self._upbit.sell_market_order(symbol, amount)
        if result is None:
            logger.error("Live SELL %s failed — no response", symbol)
            return None

        gross_krw = price * amount
        fee = gross_krw * UPBIT_FEE_RATE
        pnl = (price - avg_price) * amount - fee

        trade = await self._record_trade(
            symbol=symbol,
            side="sell",
            price=price,
            amount=amount,
            fee=fee,
            pnl=pnl,
            session_id=session_id,
        )
        logger.info(
            "[LIVE] SELL %s | ~price=%.2f | amount=%.8f | pnl=%.0f",
            symbol,
            price,
            amount,
            pnl,
        )
        return trade

    # -- helpers --------------------------------------------------------------

    async def _get_krw_balance(self) -> float:
        """Return available KRW from the ledger (paper) or Upbit (live)."""
        if self._mode == "paper":
            row = await self._db.fetch_one(
                "SELECT balance FROM ledger WHERE symbol = 'KRW'"
            )
            return float(row["balance"]) if row else 0.0
        else:
            return await self._upbit.get_balance_async("KRW")

    async def _get_position(self, symbol: str) -> dict[str, Any] | None:
        """Return the current position for *symbol* from the ledger."""
        row = await self._db.fetch_one(
            "SELECT symbol, balance, avg_price, unrealized_pnl "
            "FROM ledger WHERE symbol = ?",
            (symbol,),
        )
        return dict(row) if row else None

    async def _record_trade(
        self,
        *,
        symbol: str,
        side: str,
        price: float,
        amount: float,
        fee: float,
        pnl: float,
        session_id: str,
    ) -> dict[str, Any]:
        """Insert a row into the ``trades`` table and return it as a dict."""
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            """
            INSERT INTO trades (
                timestamp, symbol, side, price, amount, fee, pnl, mode,
                committee_session_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (now, symbol, side, price, amount, fee, pnl, self._mode, session_id),
        )
        return {
            "timestamp": now,
            "symbol": symbol,
            "side": side,
            "price": price,
            "amount": amount,
            "fee": fee,
            "pnl": pnl,
            "mode": self._mode,
            "committee_session_id": session_id,
        }
