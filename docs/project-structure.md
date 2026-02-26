# 프로젝트 구조 가이드 (Project Structure Guide)

## 1. 설계 원칙
- 모듈 분리 기준: PRD §2 에이전트별 역할 경계
- 네이밍: Python=snake_case, React=PascalCase
- 모든 디렉토리/파일은 PRD 섹션에 매핑

## 2. 디렉토리 트리

profitpal/
├── agents/                  # AI 에이전트 로직 (PRD §2.1)
│   ├── __init__.py
│   ├── base_agent.py         # 에이전트 베이스 클래스
│   ├── chart_analyst.py      # 차트 분석 AI
│   ├── news_sentinel.py      # 뉴스 센티널 AI
│   ├── whale_watcher.py      # 고래 모니터링 AI
│   └── chairman.py           # 최종 의사결정 AI
├── committee/                # 위원회 운영 (PRD §2.2)
│   ├── __init__.py
│   ├── orchestrator.py       # 순차 처리 큐
│   ├── blackboard.py         # TradingContext 공유 상태
│   └── voting.py             # 토론 프로토콜
├── data/                     # 데이터 수집 (PRD §2.2 감시)
│   ├── __init__.py
│   ├── upbit_stream.py       # Upbit WebSocket
│   ├── upbit_rest.py         # Upbit REST (asyncio.to_thread)
│   ├── news_fetcher.py       # CryptoPanic 폴링
│   ├── whale_tracker.py      # CryptoQuant 온체인 폴링
│   └── coin_selector.py      # 동적 코인 선정 (→ D3)
├── execution/                # 주문 실행 (PRD §2.2)
│   ├── __init__.py
│   ├── executor.py           # Paper/Live 주문
│   └── risk_manager.py       # ATR 손절, 포지션 사이징
├── persistence/              # DB (PRD §5)
│   ├── __init__.py
│   ├── database.py           # aiosqlite 연결 관리
│   ├── models.py             # Pydantic 모델
│   └── schema.sql            # 초기화 SQL
├── notification/             # 알림 (PRD §4.3)
│   ├── __init__.py
│   ├── kakao_notifier.py     # Kakao + 토큰 갱신
│   └── telegram_notifier.py  # Telegram 백업
├── dashboard/                # 대시보드 백엔드 (PRD §4)
│   ├── __init__.py
│   ├── app.py                # FastAPI + WebSocket
│   └── routes.py             # REST API 라우트
├── frontend/                 # React 프론트엔드 (PRD §4)
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── components/
│       │   ├── CoinCard.tsx           # 코인 슬롯 카드
│       │   ├── DebateFeed.tsx         # 토론 실시간 피드
│       │   ├── StrategyPopup.tsx      # 전략 강조 팝업
│       │   └── PriceChart.tsx         # Lightweight Charts
│       ├── stores/
│       │   ├── useCoinStore.ts        # Zustand: 코인 데이터
│       │   ├── useDebateStore.ts      # Zustand: 토론 피드
│       │   └── useDecisionStore.ts    # Zustand: 위원회 결정
│       ├── hooks/
│       │   └── useWebSocket.ts        # WebSocket 연결 훅
│       └── theme/
│           └── warRoomTheme.ts        # antd ConfigProvider 테마 설정
├── config/                   # 설정 관리
│   ├── __init__.py
│   └── settings.py           # pydantic-settings
├── main.py                   # 진입점 (asyncio 이벤트 루프)
├── requirements.txt          # Python 의존성
├── .env.example              # 환경변수 템플릿
└── .gitignore

## 3. 모듈별 공개 API (__init__.py)
각 모듈의 __init__.py에서 export하는 클래스/함수:
- agents: ChartAnalyst, NewsSentinel, WhaleWatcher, Chairman
- committee: CommitteeOrchestrator, TradingContext
- data: UpbitStream, UpbitRest, NewsFetcher, WhaleTracker, CoinSelector
- execution: OrderExecutor, RiskManager
- persistence: Database, models
- notification: KakaoNotifier, TelegramNotifier
- dashboard: create_app

## 4. 의존성 방향 규칙
Mermaid graph showing dependency directions:
- data → (독립)
- agents → data, persistence
- committee → agents
- execution → persistence, data
- notification → (독립)
- dashboard → committee, persistence, notification
- main.py → 모든 모듈 조립

```mermaid
graph LR
    main[main.py] --> committee
    main --> dashboard
    main --> data
    committee --> agents
    agents --> data
    agents --> persistence
    execution --> persistence
    execution --> data
    dashboard --> committee
    dashboard --> persistence
    dashboard --> notification
    notification -.-> |독립| notification
    data -.-> |독립| data
```

## 5. 네이밍 컨벤션
- Python 파일: snake_case (chart_analyst.py)
- Python 클래스: PascalCase (ChartAnalyst)
- Python 변수/함수: snake_case
- React 컴포넌트: PascalCase (CoinCard.tsx)
- React 변수/함수: camelCase
- Zustand 스토어: useCamelCaseStore (useCoinStore.ts)
- 상수: UPPER_SNAKE_CASE
- 환경변수: UPPER_SNAKE_CASE
