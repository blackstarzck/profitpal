"""Pydantic v2 models for trading data, agent decisions, and DB records."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Domain models (used at runtime by agents / committee)
# ---------------------------------------------------------------------------


class TradingContext(BaseModel):
    """Shared blackboard state passed to each agent for analysis."""

    symbol: str
    current_price: float
    ohlcv_5m: list[dict[str, Any]]
    rsi: float
    ema_short: float
    ema_long: float
    atr_14: float
    volume_24h: float
    change_rate_1h: float
    news_summary: str | None = None
    whale_activity: str | None = None
    current_position: dict[str, Any] | None = None


class AgentDecision(BaseModel):
    """Individual agent's recommendation before chairman review."""

    action: Literal["buy", "sell", "hold"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    key_indicators: list[str]


class ChairmanDecision(BaseModel):
    """Final aggregated decision from the chairman agent."""

    final_action: Literal["buy", "sell", "hold"]
    confidence: float = Field(ge=0.0, le=1.0)
    entry_price: float | None = None
    stop_loss_price: float | None = None
    take_profit_price: float | None = None
    position_size_pct: float = Field(ge=0.0, le=0.2)
    reasoning: str
    dissenting_opinions: list[str]


# ---------------------------------------------------------------------------
# Database record models (mirror schema.sql tables)
# ---------------------------------------------------------------------------


class TradeRecord(BaseModel):
    """Row from the ``trades`` table."""

    id: int | None = None
    timestamp: str | None = None
    symbol: str
    side: Literal["buy", "sell"]
    price: float
    amount: float
    fee: float = 0.0
    slippage: float = 0.0
    pnl: float = 0.0
    mode: Literal["paper", "live"]
    committee_session_id: str


class LedgerEntry(BaseModel):
    """Row from the ``ledger`` table."""

    id: int | None = None
    timestamp: str | None = None
    symbol: str
    balance: float = 0.0
    avg_price: float = 0.0
    unrealized_pnl: float = 0.0


class MarketSnapshot(BaseModel):
    """Row from the ``market_snapshots`` table."""

    id: int | None = None
    timestamp: str | None = None
    symbol: str
    price: float
    volume_24h: float | None = None
    rsi: float | None = None
    ema_short: float | None = None
    ema_long: float | None = None
    atr_14: float | None = None
    change_rate: float | None = None


class CoinSelection(BaseModel):
    """Row from the ``coin_selection`` table."""

    id: int | None = None
    timestamp: str | None = None
    selected_coins: str  # JSON array string: '["KRW-BTC", "KRW-ETH", ...]'
    selection_criteria: str | None = None
    volume_scores: str | None = None  # JSON object string
    volatility_scores: str | None = None  # JSON object string
