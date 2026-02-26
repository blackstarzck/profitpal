# API 명세서 (API Specification)

## 1. 개요
시스템에서 사용하는 5개 외부 API와 1개 백업 채널의 명세입니다.
- Upbit: 실시간 시세 조회 및 주문 실행
- Google Gemini: 시장 데이터 분석 및 에이전트 간 토론
- CryptoPanic: 암호화폐 뉴스 감성 분석 데이터 수집
- CryptoQuant: 온체인 데이터 기반 고래(대형 투자자)의 자금 흐름 추적
- Kakao: 사용자 대상 거래 알림 및 상태 보고
- Telegram: 카카오 알림 장애 시 사용하는 백업 채널

## 2. Upbit API
### 2.1 인증
Upbit API는 JWT(JSON Web Token) 방식을 사용합니다. Access Key와 Secret Key를 이용해 토큰을 생성하며, 파라미터가 있는 요청은 해당 파라미터를 해싱하여 `query_hash`를 페이로드에 포함해야 합니다.

```python
import jwt
import uuid
import hashlib
from urllib.parse import urlencode

access_key = 'UPBIT_OPEN_API_ACCESS_KEY'
secret_key = 'UPBIT_OPEN_API_SECRET_KEY'

# 파라미터가 있는 경우 query_hash 생성 예시
params = {'market': 'KRW-BTC'}
query_string = urlencode(params).encode()
m = hashlib.sha512()
m.update(query_string)
query_hash = m.hexdigest()

payload = {
    'access_key': access_key,
    'nonce': str(uuid.uuid4()),
    'query_hash': query_hash,
    'query_hash_alg': 'SHA512',
}

jwt_token = jwt.encode(payload, secret_key)
authorization_token = f'Bearer {jwt_token}'
```

### 2.2 사용하는 엔드포인트

| 엔드포인트 | 메서드 | 용도 |
|-----------|--------|------|
| /v1/market/all | GET | 전체 마켓 코드 조회 (코인 선정용) |
| /v1/ticker | GET | 현재가 및 전일 대비 변동 조회 |
| /v1/candles/minutes/5 | GET | 5분 단위 OHLCV 데이터 조회 |
| /v1/accounts | GET | 보유 자산 및 주문 가능 잔고 조회 |
| /v1/orders | POST | 시장가 매수/매도 주문 실행 |
| /v1/orderbook | GET | 호가창 정보 (매수/매도 잔량) 조회 |

**요청 및 응답 예시**
- **현재가 조회 (GET /v1/ticker?markets=KRW-BTC)**
  - 응답: `[{"market":"KRW-BTC","trade_price":95000000.0,"change":"RISE",...}]`
- **시장가 매수 주문 (POST /v1/orders)**
  - 요청: `{"market":"KRW-BTC","side":"bid","price":"10000","ord_type":"price"}`
  - 응답: `{"uuid":"...","side":"bid","ord_type":"price","price":"10000","state":"wait",...}`

### 2.3 WebSocket 스트림
실시간 시세 업데이트를 위해 WebSocket 연결을 유지합니다.
- **구독 메시지**: `[{"ticket":"UNIQUE_TICKET_ID"},{"type":"ticker","codes":["KRW-BTC", "KRW-ETH"]},{"format":"SIMPLE"}]`
- **수신 데이터 구조**: `{"ty":"ticker","cd":"KRW-BTC","tp":95000000.0,"pcp":94000000.0,...}`

### 2.4 레이트 리밋 예산
| 카테고리 | 제한 | 시스템 예상 사용량 | 여유분 |
|---------|------|-----------------|------|
| Quotation (시세) | 10 req/s | ~3-5 req/s | 50-70% |
| Exchange Orders (주문) | 8 req/s | <1 req/s | 87% |
| Exchange Other (기타) | 3 req/s | ~1 req/s | 66% |
| WebSocket | 5 conn/IP | 1-2 conn | 60% |

## 3. Google Gemini API
### 3.1 인증
API Key를 사용하여 인증합니다. 클라이언트 생성 시 API Key를 주입합니다.

### 3.2 SDK 사용
최신 `google-genai` SDK를 사용하며, Pydantic 모델을 통한 구조화된 응답(JSON Mode)을 활용합니다.

```python
from google import genai
from pydantic import BaseModel

class TradingDecision(BaseModel):
    decision: str  # BUY, SELL, HOLD
    confidence: float
    reason: str

client = genai.Client(api_key='GEMINI_API_KEY')
response = client.models.generate_content(
    model='gemini-1.5-flash',
    contents='BTC 현재가 9500만원, 5분봉 골든크로스 발생. 분석해줘.',
    config={
        'response_mime_type': 'application/json',
        'response_schema': TradingDecision,
    }
)
# response.parsed를 통해 객체 형태로 즉시 사용 가능
```

### 3.3 주요 기능
- **generate_content()**: 단일 에이전트의 시장 분석 및 판단 요청.
- **client.chats.create()**: 여러 에이전트(기술 분석가, 뉴스 분석가 등) 간의 토론 구현.

### 3.4 레이트 리밋 (Free Tier 기준)
| 모델 | RPM (분당 요청) | RPD (일일 요청) | TPM (분당 토큰) | 시스템 사용량 |
|------|-----|-----|-----|-------------|
| Gemini 1.5 Flash | 15 | 1,500 | 1,000,000 | ~8-12 RPM |

### 3.5 프롬프트 및 응답 예시
- **프롬프트**: "RSI 75, 볼린저 밴드 상단 돌파. 매도 관점에서 분석하라."
- **응답**: `{"decision": "SELL", "confidence": 0.85, "reason": "과매수 신호와 밴드 상단 저항이 겹침"}`

## 4. CryptoPanic API
뉴스의 감성 수치를 수집하여 시장 분위기를 파악합니다.
- **인증**: `auth_token` 쿼리 파라미터 사용.
- **엔드포인트**: `GET /api/v1/posts/?currencies=BTC&filter=hot`
- **응답 JSON 예시**:
```json
{
  "results": [
    {
      "title": "Bitcoin Institutional Adoption Increases",
      "votes": {
        "bullish": 45,
        "bearish": 2,
        "positive": 30,
        "negative": 1
      }
    }
  ]
}
```
- **레이트 리밋**: 300 RPM 제공. 시스템은 1분 간격으로 폴링하여 약 5 RPM을 소비합니다.

## 5. CryptoQuant API
온체인 데이터 기반으로 거래소 자금 흐름과 고래 비율을 추적합니다.
- **인증**: `Authorization: Bearer {API_KEY}` 헤더 사용.
- **Base URL**: `https://api.cryptoquant.com/v1`
- **주요 엔드포인트**:
  - `GET /{asset}/exchange-flows/inflow?exchange=upbit&window=hour&limit=1`
  - `GET /{asset}/exchange-flows/outflow?exchange=upbit&window=hour&limit=1`
  - `GET /{asset}/exchange-flows/netflow?exchange=upbit&window=hour&limit=1`
  - `GET /{asset}/flow-indicator/exchange-whale-ratio?window=hour&limit=1`
- **응답 JSON 예시**:
```json
{
  "status": { "code": 200, "message": "success" },
  "result": {
    "data": [
      {
        "datetime": "2026-02-26T00:00:00.000Z",
        "inflow": 1250.45,
        "exchange": "upbit"
      }
    ]
  }
}
```
- **레이트 리밋**: Professional 플랜 기준 10-30 RPM. 시스템은 2분 간격 폴링으로 약 2 RPM(요청 4건/사이클)을 소비합니다.

## 6. Kakao 메시징 API
### 6.1 OAuth2 토큰 관리
사용자 인증 후 발급받은 토큰을 주기적으로 갱신합니다.

```mermaid
sequenceDiagram
    participant Bot as Trading Bot
    participant Kakao as Kakao Auth Server
    
    Note over Bot: access_token 만료 (6시간)
    Bot->>Kakao: POST /oauth/token (grant_type=refresh_token)
    Kakao-->>Bot: 새로운 access_token & refresh_token
    Note over Bot: DB에 새로운 토큰 정보 저장
```

### 6.2 메시지 전송 엔드포인트
- **URL**: `POST /v2/api/talk/memo/default/send`
- **요청 예시**:
```json
{
  "template_object": {
    "object_type": "text",
    "text": "[ProfitPal] 매수 알림\n종목: KRW-BTC\n가격: 95,000,000원\n사유: 골든크로스 발생",
    "link": { "web_url": "https://upbit.com" }
  }
}
```
- **제한 사항**: 텍스트 템플릿은 최대 200자까지 지원합니다.

### 6.3 레이트 리밋
- 발신자당 하루 최대 100건의 메시지 전송이 가능합니다.

## 7. Telegram Bot API (백업)
카카오 알림 서비스 장애 시 비상 연락망으로 사용합니다.
- **인증**: Bot Token (HTTP API) 사용.
- **엔드포인트**: `POST /bot{TOKEN}/sendMessage`
- **요청 예시**: `{"chat_id": "USER_CHAT_ID", "text": "비상: 카카오 알림 전송 실패. 현재 BTC 매도 완료."}`
- **레이트 리밋**: 전체 초당 30건, 동일 채팅방 초당 1건 제한이 있습니다.

## 8. 전체 API 레이트 리밋 대시보드
| API 서비스 | 제한 수치 | 시스템 사용량 | 여유분 | 폴링/호출 주기 |
|-----------|----------|-------------|------|--------------|
| Upbit (시세) | 10 req/s | 4 req/s | 60% | 1초 (또는 실시간) |
| Upbit (주문) | 8 req/s | <1 req/s | 90% | 이벤트 발생 시 |
| Gemini Flash | 15 RPM | 10 RPM | 33% | 1분 |
| CryptoPanic | 300 RPM | 5 RPM | 98% | 1분 |
| CryptoQuant | 10-30 RPM | 2 RPM | 80% | 2분 |
| Kakao 메시지 | 100 msg/day | 20 msg/day | 80% | 이벤트 발생 시 |
| Telegram | 30 msg/s | <1 msg/s | 99% | 장애 발생 시 |
