# 데이터베이스 스키마 (Database Schema)

## 1. 개요
- SQLite 선택 근거: 설정이 필요 없고 파일 기반으로 동작하며 단일 사용자 앱에 최적화되어 있습니다.
- WAL(Write-Ahead Logging) 모드 설정으로 비동기 환경에서 데이터 안전성을 확보합니다.
- aiosqlite 라이브러리를 사용하여 비동기 방식으로 데이터베이스에 접근합니다.
- 데이터베이스 파일 경로: `profitpal.db`

## 2. 테이블 정의

### 2.1 trades (거래 내역)
실제 또는 가상으로 체결된 모든 거래 기록을 저장합니다.
```sql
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
```

### 2.2 ledger (잔고 원장)
현재 보유 중인 자산과 평균 매수 단가를 관리합니다.
```sql
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    symbol TEXT NOT NULL,
    balance REAL NOT NULL DEFAULT 0.0,
    avg_price REAL DEFAULT 0.0,
    unrealized_pnl REAL DEFAULT 0.0
);
```
- 초기 상태: KRW 잔고 1,000,000원 (포지션당 최대 20% 제한 적용)

### 2.3 agent_decisions (에이전트 결정 로그)
각 에이전트가 내린 판단과 그 근거를 기록합니다.
```sql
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
```

### 2.4 market_snapshots (시장 스냅샷)
분석에 필요한 시장 지표와 가격 정보를 저장합니다.
```sql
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
```

### 2.5 coin_selection (동적 코인 선정 이력)
거래 대상으로 선정된 코인 목록과 선정 기준을 기록합니다.
```sql
CREATE TABLE IF NOT EXISTS coin_selection (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    selected_coins TEXT NOT NULL,  -- JSON array: ["KRW-BTC", "KRW-ETH", ...]
    selection_criteria TEXT,
    volume_scores TEXT,  -- JSON object
    volatility_scores TEXT  -- JSON object
);
```

## 3. 인덱스 전략
조회 성능 최적화를 위해 주요 필드에 인덱스를 생성합니다.
```sql
CREATE INDEX idx_trades_symbol_ts ON trades(symbol, timestamp);
CREATE INDEX idx_trades_mode_ts ON trades(mode, timestamp);
CREATE INDEX idx_trades_session ON trades(committee_session_id);
CREATE INDEX idx_decisions_session ON agent_decisions(session_id);
CREATE INDEX idx_decisions_symbol_ts ON agent_decisions(symbol, timestamp);
CREATE INDEX idx_snapshots_symbol_ts ON market_snapshots(symbol, timestamp);
CREATE INDEX idx_coin_selection_ts ON coin_selection(timestamp);
```

## 4. 초기화 SQL 스크립트
데이터베이스를 처음 생성할 때 실행하는 전체 스크립트입니다.
```sql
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
```

## 5. 데이터 보존 정책
저장 공간 관리와 성능 유지를 위해 주기적으로 오래된 데이터를 정리합니다.
- 슬라이딩 윈도우: 일반 데이터는 최근 7일간의 기록을 유지합니다.
- agent_decisions: 코인별로 최근 100건의 결정 로그를 유지합니다.
- market_snapshots: 최근 24시간 동안의 스냅샷만 유지합니다.

정리 쿼리 예시:
```sql
-- 24시간이 지난 시장 스냅샷 삭제
DELETE FROM market_snapshots WHERE timestamp < datetime('now', '-1 day');

-- 전체 결정 로그 중 최신 500건을 제외하고 삭제
DELETE FROM agent_decisions WHERE id NOT IN (
    SELECT id FROM agent_decisions ORDER BY timestamp DESC LIMIT 500
);
```

## 6. 쿼리 패턴 예시

### 세션별 거래 및 결정 내역 조인
```sql
SELECT t.*, d.reasoning_summary 
FROM trades t 
JOIN agent_decisions d ON t.committee_session_id = d.session_id 
WHERE d.agent_role = 'chairman';
```

### 일별 PnL 집계
```sql
SELECT date(timestamp) as trade_date, sum(pnl) as daily_pnl 
FROM trades 
GROUP BY trade_date;
```

### 코인별 최근 결정 조회
```sql
SELECT * FROM agent_decisions 
WHERE symbol = 'KRW-BTC' 
ORDER BY timestamp DESC 
LIMIT 1;
```
