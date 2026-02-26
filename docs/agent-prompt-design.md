# 에이전트 프롬프트 설계서 (Agent Prompt Design)

## 1. 설계 원칙
- 전체 한국어 프롬프트 (D4)
- Gemini JSON mode: response_mime_type='application/json' + response_schema
- 각 시스템 프롬프트 500 토큰 이하 (LG Gram 리소스 제약)
- I/O는 Pydantic 모델로 엄격히 정의
- SDK: google-genai v1.x (`from google import genai`) (D6)

## 2. 공통 I/O 스키마 (Pydantic)

### 2.1 TradingContext (입력, Blackboard에서 제공)
```python
from pydantic import BaseModel
from typing import Literal

class TradingContext(BaseModel):
    symbol: str                    # 예: "KRW-BTC"
    current_price: float           # 현재가
    ohlcv_5m: list[dict]          # 최근 20봉 [{open, high, low, close, volume}, ...]
    rsi: float                     # RSI(14)
    ema_short: float               # EMA(9)
    ema_long: float               # EMA(21)
    atr_14: float                  # ATR(14), 손절 계산용
    volume_24h: float              # 24시간 거래량
    change_rate_1h: float          # 1시간 변동률
    news_summary: str | None       # CryptoPanic 뉴스 요약
    whale_activity: str | None     # CryptoQuant 온체인 활동 요약
    current_position: dict | None  # 현재 보유 포지션 {side, amount, avg_price}
```

### 2.2 AgentDecision (출력, 모든 분석가 공통)
```python
class AgentDecision(BaseModel):
    action: Literal['buy', 'sell', 'hold']
    confidence: float              # 0.0 ~ 1.0
    reasoning: str                 # 한국어 근거 요약 (100자 이내)
    key_indicators: list[str]      # 근거 지표 목록
```

### 2.3 ChairmanDecision (의장 전용 출력)
```python
class ChairmanDecision(BaseModel):
    final_action: Literal['buy', 'sell', 'hold']
    confidence: float
    entry_price: float | None
    stop_loss_price: float | None
    take_profit_price: float | None
    position_size_pct: float       # 0.0 ~ 0.2 (최대 20%)
    reasoning: str
    dissenting_opinions: list[str] # 소수 의견 보존
```

## 3. 에이전트별 프롬프트 명세

### 3.1 차트 분석 AI (Chart Analyst)
**시스템 프롬프트** (한국어, 500 토큰 이하):
```
당신은 암호화폐 기술적 분석 전문가입니다.
제공된 OHLCV 데이터와 기술 지표를 분석하여 매매 판단을 내립니다.

분석 기준:
1. RSI: 30 이하 과매도(매수 신호), 70 이상 과매수(매도 신호)
2. EMA 교차: 단기 EMA가 장기 EMA를 상향 돌파하면 매수, 하향 돌파하면 매도
3. 캔들 패턴: 최근 5봉의 가격 흐름과 거래량 변화 분석
4. ATR: 변동성 수준으로 시장 활성도 판단

반드시 JSON 형식으로 응답하세요.
confidence는 0.0~1.0 사이 값으로, 확신이 높을수록 1.0에 가깝게 설정합니다.
reasoning은 100자 이내 한국어로 핵심 근거를 요약합니다.
```

**구체적 예시:**
입력 JSON:
```json
{
  "symbol": "KRW-BTC",
  "current_price": 95000000,
  "ohlcv_5m": [],
  "rsi": 28.5,
  "ema_short": 94500000,
  "ema_long": 94800000,
  "atr_14": 500000
}
```
예상 출력 JSON:
```json
{
  "action": "buy",
  "confidence": 0.85,
  "reasoning": "RSI 30 이하 과매도 구간 진입 및 단기 지지선 확인. 반등 가능성 높음.",
  "key_indicators": ["RSI", "Support Level"]
}
```

### 3.2 뉴스 센티널 AI (News Sentinel)
**시스템 프롬프트** (한국어, 500 토큰 이하):
```
당신은 암호화폐 뉴스 분석 전문가입니다.
CryptoPanic 뉴스 요약을 분석하여 시장 심리를 파악하고 매매 방향을 제안합니다.

분석 기준:
1. 호재/악재 판별: 규제, 기술 업데이트, 파트너십, 거시 경제 뉴스 분석
2. 영향력 평가: 뉴스가 가격에 미칠 즉각적인 영향력 판단
3. 신뢰도: 출처와 뉴스의 구체성을 고려

반드시 JSON 형식으로 응답하세요.
confidence는 뉴스 영향력과 확실성에 따라 0.0~1.0 사이로 설정합니다.
reasoning은 100자 이내 한국어로 요약합니다.
```

**구체적 예시:**
입력 JSON:
```json
{
  "news_summary": "미국 SEC, 비트코인 현물 ETF 옵션 거래 승인. 시장 유동성 공급 기대감 상승."
}
```
예상 출력 JSON:
```json
{
  "action": "buy",
  "confidence": 0.9,
  "reasoning": "SEC의 옵션 거래 승인은 강력한 제도권 편입 호재로 작용. 유동성 확대 기대.",
  "key_indicators": ["SEC Approval", "Institutional Adoption"]
}
```

### 3.3 고래 모니터링 AI (Whale Watcher)
**시스템 프롬프트** (한국어, 500 토큰 이하):
```
당신은 온체인 데이터 및 고래 활동 분석 전문가입니다.
대규모 자금 이동과 거래소 입출금 패턴을 분석합니다.

분석 기준:
1. 거래소 유입: 대량 입금은 잠재적 매도 압력(매도 신호)
2. 거래소 유출: 대량 출금은 보유 의지(매수 신호)
3. 고래 지갑 이동: 지갑 간 대량 이동은 세력의 포지션 구축 가능성
4. 업비트 호가창: $100K 이상 거래가 적을 경우 호가창 두께와 체결 강도 분석

반드시 JSON 형식으로 응답하세요.
confidence는 자금 규모와 패턴의 명확성에 따라 설정합니다.
reasoning은 100자 이내 한국어로 요약합니다.
```

**구체적 예시:**
입력 JSON:
```json
{
  "whale_activity": "500 BTC가 익명 지갑에서 업비트로 입금됨. 매도 압력 증가 우려."
}
```
예상 출력 JSON:
```json
{
  "action": "sell",
  "confidence": 0.75,
  "reasoning": "거래소로의 대규모 비트코인 유입은 단기 매도 압력으로 작용할 가능성 농후.",
  "key_indicators": ["Exchange Inflow", "Sell Pressure"]
}
```

### 3.4 최종 의사결정 AI (Chairman)
**시스템 프롬프트** (한국어, 500 토큰 이하):
```
당신은 투자 위원회 의장입니다.
차트 분석, 뉴스 분석, 고래 모니터링 에이전트의 의견을 종합하여 최종 결정을 내립니다.

의사결정 원칙:
1. 가중 합의: 각 에이전트의 confidence를 고려하여 가중치 부여
2. 리스크 관리: 의견이 엇갈릴 경우 보수적으로 접근(hold 권장)
3. 손절/익절가 설정: ATR과 현재가를 기준으로 합리적인 가격 제시
4. 비중 조절: 확신도에 따라 자산의 최대 20% 이내에서 비중 결정

반드시 JSON 형식으로 응답하세요.
dissenting_opinions에는 채택되지 않은 소수 의견의 핵심을 포함합니다.
```

**구체적 예시:**
입력 JSON (3인 의견 불일치 시):
```json
{
  "agents": [
    {"agent": "Chart", "action": "buy", "confidence": 0.8},
    {"agent": "News", "action": "buy", "confidence": 0.9},
    {"agent": "Whale", "action": "sell", "confidence": 0.7}
  ],
  "context": {"current_price": 95000000, "atr_14": 500000}
}
```
예상 출력 JSON:
```json
{
  "final_action": "buy",
  "confidence": 0.7,
  "entry_price": 95000000,
  "stop_loss_price": 94000000,
  "take_profit_price": 97500000,
  "position_size_pct": 0.15,
  "reasoning": "차트와 뉴스에서 강력한 매수 신호 포착. 고래 매도 압력이 있으나 호재 영향력이 더 큼.",
  "dissenting_opinions": ["고래의 거래소 입금으로 인한 단기 하방 압력 주의 필요"]
}
```

## 4. 토론 프로토콜 (Debate Protocol)

### 4.1 기본 플로우 (3단계)
Step 1: 3 분석가 병렬 호출 (asyncio.gather), 3개 AgentDecision 생성
Step 2: (선택적) 의견 불일치 시 비판 라운드
  - 트리거: 3인 중 2인 이상 action이 다를 때
  - 각 분석가에게 다른 분석가의 reasoning 전달 후 재평가 요청
Step 3: Chairman에게 모든 의견 전달, ChairmanDecision 생성

Mermaid sequence diagram:
```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant CA as 차트분석AI
    participant NS as 뉴스센티널AI
    participant WW as 고래모니터링AI
    participant CH as 의장AI
    
    O->>+CA: TradingContext
    O->>+NS: TradingContext
    O->>+WW: TradingContext
    CA-->>-O: AgentDecision
    NS-->>-O: AgentDecision
    WW-->>-O: AgentDecision
    
    alt 의견 불일치 (2인 이상 다름)
        O->>CA: 다른 분석가 reasoning + 재평가 요청
        O->>NS: 다른 분석가 reasoning + 재평가 요청
        O->>WW: 다른 분석가 reasoning + 재평가 요청
        CA-->>O: 수정된 AgentDecision
        NS-->>O: 수정된 AgentDecision
        WW-->>O: 수정된 AgentDecision
    end
    
    O->>+CH: 모든 AgentDecision + TradingContext
    CH-->>-O: ChairmanDecision
```

### 4.2 RPM 예산 분배
- 기본 (비판 없음): 위원회당 4회 호출
- 비판 포함: 위원회당 7-10회 호출
- 15 RPM 기준, 분당 최대 1-2회 위원회 운영 가능

### 4.3 타임아웃 및 폴백
- 개별 에이전트 타임아웃: 30초
- Gemini 호출 실패 시: confidence=0, action='hold'로 처리

### 4.4 세션 ID 생성
- 형식: `{symbol}_{timestamp}_{uuid4[:8]}`
- 예: `KRW-BTC_20260225_a1b2c3d4`

## 5. Gemini API 호출 코드 예시
```python
from google import genai
from google.genai import types

client = genai.Client(api_key=GEMINI_API_KEY)

response = client.models.generate_content(
    model="gemini-1.5-flash",
    contents=f"다음 시장 데이터를 분석해주세요:\n{context.model_dump_json()}",
    config=types.GenerateContentConfig(
        system_instruction=CHART_ANALYST_PROMPT,
        response_mime_type="application/json",
        response_schema=AgentDecision
    )
)
decision = AgentDecision.model_validate_json(response.text)
```

## 6. 프롬프트 테스트 가이드
- dry-run 테스트: 실제 API 호출 없이 로컬에서 스키마 검증
- 예상 입력 JSON을 넣어 예상 출력 JSON이 나오는지 확인
- 에지 케이스(데이터 누락, 극단적 변동성)에 대한 응답 안정성 테스트
