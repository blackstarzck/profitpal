# 시스템 아키텍처 (System Architecture)

## 1. 아키텍처 개요
이 시스템은 단일 프로세스 기반의 asyncio 애플리케이션이다. 마이크로서비스나 외부 메시지 브로커 같은 복잡한 엔터프라이즈 패턴을 배제하고 파이썬의 비동기 루프만으로 모든 기능을 수행한다. 전체 구조는 Producer-Consumer 패턴과 Blackboard 패턴을 결합했다. 데이터 수집기가 이벤트를 생성하면 큐를 거쳐 AI 위원회가 이를 처리한다. 모든 상태는 공유 객체인 Blackboard에 저장되어 실시간으로 대시보드에 전달되는 구조다.

## 2. 시스템 구성도 (Mermaid 다이어그램)
```mermaid
flowchart TB
    subgraph DataLayer["데이터 수집 계층"]
        UW[Upbit WebSocket\n실시간 시세]
        UR[Upbit REST\nasyncio.to_thread]
        NF[CryptoPanic\n뉴스 폴링]
        WA[CryptoQuant
온체인 고래 추적]
        CS[Coin Selector\n동적 코인 선정]
    end
    
    subgraph CoreEngine["핵심 엔진"]
        EQ[asyncio.Queue\n이벤트 큐]
        BB[Blackboard\nTradingContext]
        CO[Committee Orchestrator\n순차 처리 큐]
    end
    
    subgraph AIAgents["AI 위원회"]
        CA[차트 분석 AI]
        NS[뉴스 센티널 AI]
        WW[고래 모니터링 AI]
        CH[의장 AI]
    end
    
    subgraph Execution["실행 계층"]
        EX[Order Executor\nPaper/Live]
        RM[Risk Manager\nATR 손절]
    end
    
    subgraph Output["출력 계층"]
        KK[Kakao 알림]
        TG[Telegram 백업]
        DB[(SQLite\naiosqlite)]
        WS[FastAPI WebSocket]
        FE[React + antd\n대시보드]
    end
    
    UW & UR & NF & WA --> EQ
    CS --> BB
    EQ --> BB
    BB --> CO
    CO --> CA & NS & WW
    CA & NS & WW --> CH
    CH --> EX
    EX --> RM
    EX --> DB
    CH --> KK & TG
    BB --> WS --> FE
```

## 3. 에이전트 아키텍처
### 3.1 에이전트 역할 정의
- **ChartAnalyst**: 5분봉 캔들 패턴과 EMA, RSI 같은 기술적 지표를 분석한다.
- **NewsSentinel**: CryptoPanic 등에서 수집한 실시간 뉴스의 긍정 및 부정 감성을 분석한다.
- **WhaleWatcher**: 온체인 데이터와 CryptoQuant를 통해 거래소 자금 흐름과 고래 비율을 추적한다.
- **Chairman**: 세 분석가의 의견을 종합하여 최종 매수, 매도, 관망 결정을 내린다.

### 3.2 에이전트 통신 프로토콜
모든 에이전트는 `TradingContext`라는 Blackboard 객체를 공유한다. 이 객체는 현재 시장 상황과 분석에 필요한 모든 데이터를 담고 있다.

```python
class TradingContext:
    symbol: str
    current_price: float
    ohlcv_5m: list[dict]  # 최근 20봉
    rsi: float
    ema_short: float
    ema_long: float
    atr_14: float
    volume_24h: float
    change_rate_1h: float
    news_summary: str | None
    whale_activity: str | None
    current_position: dict | None
```

### 3.3 에이전트 출력 스키마
각 에이전트는 사전에 정의된 JSON 스키마에 따라 결과를 출력한다. 의장은 분석가들의 JSON 데이터를 입력받아 최종 의사결정 객체를 생성한다.

## 4. 위원회 운영 메커니즘
### 4.1 트리거 조건
위원회는 다음 조건 중 하나라도 충족되면 소집된다.
- 5분 기준 가격 변동률이 ±2%를 초과할 때
- 거래량이 최근 평균의 3배 이상 급등할 때
- 고래의 대규모 이동이 감지될 때
- 위 조건이 없더라도 5분마다 주기적으로 스캔을 수행한다.

### 4.2 순차 처리 큐 설계
Gemini API의 RPM 제한(분당 15회)을 준수하기 위해 여러 코인을 동시에 분석하지 않고 순차적으로 처리한다. 분석 우선순위는 다음 공식으로 계산한다.
`우선순위 스코어 = 변동성(ATR) × 0.6 + 거래량 변화율 × 0.4`

**RPM 예산 테이블:**
| 단계 | API 호출 수 | 소요 시간 |
| :--- | :--- | :--- |
| 3 분석가 병렬 호출 | 3 | 약 2~3초 |
| 의장 종합 판단 | 1 | 약 2~3초 |
| 토론 및 비판 라운드 (선택적) | 2~4 | 약 4~8초 |
| **합계** | **6~8** | **약 10~15초** |
| **분당 가능 위원회 수** | **1~2회** | **15 RPM 이내** |

### 4.3 토론 프로토콜
```mermaid
sequenceDiagram
    participant CO as Committee Orchestrator
    participant AG as Analysts (Chart, News, Whale)
    participant CH as Chairman
    participant EX as Executor

    CO->>AG: 분석 요청 (asyncio.gather)
    AG-->>CO: 개별 분석 결과 반환
    CO->>CH: 종합 판단 요청
    alt 의견 불일치 시
        CH->>AG: 재검토 및 비판 요청
        AG-->>CH: 수정된 의견 제출
    end
    CH->>EX: 최종 결정 전달 (Buy/Sell/Hold)
```

## 5. 코인 동적 선정 모듈
매 시간마다 업비트 KRW 마켓의 모든 코인을 전수 조사하여 감시 대상을 갱신한다.
- 선정 공식: `score = 거래량 순위 × 0.5 + 변동성 순위 × 0.5`
- 상위 5개 코인을 선정하여 집중 모니터링한다.
- 현재 포지션을 보유 중인 코인은 순위에서 밀려나더라도 리스트에서 제거하지 않고 유지한다.

## 6. 실행 엔진 (Order Executor)
- **Paper Trading**: 실제 주문 대신 SQLite 데이터베이스를 사용하여 가상 지갑 잔고와 거래 이력을 관리한다.
- **Live Trading**: `pyupbit` 라이브러리를 사용한다. 네트워크 지연으로 인한 이벤트 루프 차단을 막기 위해 `asyncio.to_thread()`로 래핑하여 실행한다.
- **지능형 손절**: 5분봉 기준 ATR(14) 지표를 활용한다.
  - 손절가(Stop Loss) = 진입가 - (ATR × 1.5)
  - 익절가(Take Profit) = 진입가 + (ATR × 2.0)
- **포지션 사이징**: 단일 종목에 전체 자산의 최대 20%까지만 투입한다.
- **모드 전환**: `TRADING_MODE` 환경변수 설정에 따라 모의 투자와 실전 투자를 즉시 전환한다.

## 7. 알림 시스템
- 카카오톡을 기본 알림 채널로 사용하며 일일 100건 한도를 준수한다. 텔레그램은 백업 채널로 운영한다.
- 동일한 코인에 대해 짧은 시간 내 반복적인 알림이 발생하는 것을 방지하기 위해 60초의 쿨다운 타임을 적용한다.
- 알림 메시지 예시: `위원회 결론: [BTC] 강력 매수 진입 | 가격: 50,000,000`

## 8. 에러 처리 및 복구
- **Gemini API 실패**: 특정 에이전트의 호출이 실패하면 해당 에이전트의 신뢰도를 0으로 설정하고 '관망(hold)' 의견으로 처리한다.
- **Upbit API 429 에러**: 요청 제한 발생 시 1초부터 시작하여 최대 8초까지 지수 백오프 방식으로 재시도한다.
- **WebSocket 단절**: 연결이 끊기면 10초 간격으로 최대 5회까지 자동 재연결을 시도한다.
- **시스템 크래시**: 프로그램 재시작 시 SQLite에 저장된 마지막 포지션 상태를 불러와 중단된 지점부터 복구한다.

## 9. 대시보드 백엔드
FastAPI를 사용하여 프론트엔드와 통신한다.
- **WebSocket 엔드포인트**:
  - `/ws/ticker`: 실시간 시세 정보 전송
  - `/ws/debate`: AI 위원회의 실시간 토론 내용 중계
  - `/ws/decisions`: 최종 매매 결정 사항 전송
- **REST 엔드포인트**:
  - `GET /api/portfolio`: 현재 보유 자산 및 수익률 조회
  - `GET /api/history`: 과거 거래 내역 조회
- 프론트엔드는 React와 Ant Design(antd)을 사용하며, Zustand로 전역 상태를 관리하여 WebSocket 데이터를 실시간으로 화면에 반영한다.
