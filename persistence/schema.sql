-- WAL 모드 활성화
PRAGMA journal_mode=WAL;

-- 테이블 생성
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    price REAL NOT NULL,
    amount REAL NOT NULL,
    fee REAL NOT NULL DEFAULT 0.0,
    slippage REAL DEFAULT 0.0,
    pnl REAL DEFAULT 0.0,
    mode TEXT NOT NULL CHECK (mode IN ('paper', 'live')),
    committee_session_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    symbol TEXT NOT NULL,
    balance REAL NOT NULL DEFAULT 0.0,
    avg_price REAL DEFAULT 0.0,
    unrealized_pnl REAL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS agent_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    session_id TEXT NOT NULL,
    agent_role TEXT NOT NULL CHECK (agent_role IN ('chart_analyst', 'news_sentinel', 'whale_watcher', 'chairman')),
    symbol TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('buy', 'sell', 'hold')),
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    reasoning_summary TEXT,
    raw_prompt_tokens INTEGER DEFAULT 0,
    raw_completion_tokens INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    symbol TEXT NOT NULL,
    price REAL NOT NULL,
    volume_24h REAL,
    rsi REAL,
    ema_short REAL,
    ema_long REAL,
    atr_14 REAL,
    change_rate REAL
);

CREATE TABLE IF NOT EXISTS coin_selection (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    selected_coins TEXT NOT NULL,
    selection_criteria TEXT,
    volume_scores TEXT,
    volatility_scores TEXT
);

-- 인덱스 생성
CREATE INDEX idx_trades_symbol_ts ON trades(symbol, timestamp);
CREATE INDEX idx_trades_mode_ts ON trades(mode, timestamp);
CREATE INDEX idx_trades_session ON trades(committee_session_id);
CREATE INDEX idx_decisions_session ON agent_decisions(session_id);
CREATE INDEX idx_decisions_symbol_ts ON agent_decisions(symbol, timestamp);
CREATE INDEX idx_snapshots_symbol_ts ON market_snapshots(symbol, timestamp);
CREATE INDEX idx_coin_selection_ts ON coin_selection(timestamp);

-- 초기 데이터 삽입 (가상 투자금 1,000,000 KRW)
INSERT INTO ledger (symbol, balance, avg_price) VALUES ('KRW', 1000000.0, 1.0);
