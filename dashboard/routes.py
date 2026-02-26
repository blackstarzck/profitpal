"""REST API routes for the ProfitPal dashboard."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from persistence.models import LedgerEntry, TradeRecord  # noqa: F401 — kept for reference

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Lightweight liveness probe for frontend readiness gating."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Response models (API-layer only; data models live in persistence.models)
# ---------------------------------------------------------------------------


class HoldingItem(BaseModel):
    """A single asset holding with unrealized PnL."""

    symbol: str = Field(..., description="Market symbol, e.g. KRW-BTC")
    quantity: float = Field(..., description="Amount of the asset held")
    avg_buy_price: float = Field(..., description="Average purchase price (KRW)")
    current_price: float = Field(..., description="Latest market price (KRW)")
    unrealized_pnl: float = Field(
        ..., description="Unrealized profit/loss in KRW"
    )
    unrealized_pnl_pct: float = Field(
        ..., description="Unrealized profit/loss as a percentage"
    )


class PortfolioResponse(BaseModel):
    """Full portfolio snapshot."""

    total_value: float = Field(
        ..., description="Total portfolio value in KRW (cash + holdings)"
    )
    cash_balance: float = Field(..., description="Available KRW cash balance")
    holdings: list[HoldingItem] = Field(
        default_factory=list, description="List of current holdings"
    )
    total_unrealized_pnl: float = Field(
        ..., description="Sum of all unrealized PnL"
    )


class TradeHistoryItem(BaseModel):
    """A single historical trade record."""

    id: int
    symbol: str
    side: str = Field(..., description="BUY or SELL")
    price: float
    quantity: float
    total: float = Field(..., description="price * quantity")
    timestamp: str = Field(..., description="ISO-8601 timestamp")
    reason: str | None = Field(None, description="AI committee rationale")


class HistoryResponse(BaseModel):
    """Paginated trade history."""

    trades: list[TradeHistoryItem]
    total_count: int = Field(..., description="Total number of trade records")
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/portfolio", response_model=PortfolioResponse)
async def get_portfolio(request: Request) -> PortfolioResponse:
    """Return current holdings and unrealized PnL.

    Queries the ledger table via the Database instance on ``app.state.db``
    and enriches each entry with the latest price from the Blackboard.
    """
    db = request.app.state.db
    blackboard = request.app.state.blackboard

    try:
        ledger_rows: list[dict[str, Any]] = await db.get_ledger()
    except Exception as exc:
        logger.exception("Failed to query ledger")
        raise HTTPException(
            status_code=500,
            detail=f"Database error while fetching portfolio: {exc}",
        ) from exc

    holdings: list[HoldingItem] = []
    total_unrealized_pnl = 0.0
    holdings_value = 0.0

    for row in ledger_rows:
        symbol = row["symbol"]
        balance = float(row["balance"])
        avg_price = float(row["avg_price"])

        # Try to get current price from blackboard, fall back to avg_price
        ctx = await blackboard.get_context(symbol)
        current_price = ctx.current_price if ctx is not None else avg_price

        unrealized_pnl = (current_price - avg_price) * balance
        unrealized_pnl_pct = (
            ((current_price - avg_price) / avg_price * 100)
            if avg_price > 0
            else 0.0
        )

        holdings.append(
            HoldingItem(
                symbol=symbol,
                quantity=balance,
                avg_buy_price=avg_price,
                current_price=current_price,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_pct=round(unrealized_pnl_pct, 2),
            )
        )
        total_unrealized_pnl += unrealized_pnl
        holdings_value += current_price * balance

    try:
        cash_balance: float = await db.get_cash_balance()
    except Exception as exc:
        logger.exception("Failed to query cash balance")
        raise HTTPException(
            status_code=500,
            detail=f"Database error while fetching cash balance: {exc}",
        ) from exc

    return PortfolioResponse(
        total_value=cash_balance + holdings_value,
        cash_balance=cash_balance,
        holdings=holdings,
        total_unrealized_pnl=round(total_unrealized_pnl, 2),
    )


@router.get("/history", response_model=HistoryResponse)
async def get_history(
    request: Request,
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(
        20, ge=1, le=100, description="Records per page (max 100)"
    ),
) -> HistoryResponse:
    """Return past trade records with pagination.

    Queries the trades table via the Database instance on ``app.state.db``.
    """
    db = request.app.state.db
    offset = (page - 1) * page_size

    try:
        total_count: int = await db.get_trade_count()
        rows: list[dict[str, Any]] = await db.get_trades(
            limit=page_size, offset=offset
        )
    except Exception as exc:
        logger.exception("Failed to query trade history")
        raise HTTPException(
            status_code=500,
            detail=f"Database error while fetching trade history: {exc}",
        ) from exc

    trades = [
        TradeHistoryItem(
            id=row["id"],
            symbol=row["symbol"],
            side=row["side"],
            price=row["price"],
            quantity=row["amount"],
            total=row["price"] * row["amount"],
            timestamp=row["timestamp"],
            reason=row.get("committee_session_id"),
        )
        for row in rows
    ]

    return HistoryResponse(
        trades=trades,
        total_count=total_count,
        page=page,
        page_size=page_size,
    )
