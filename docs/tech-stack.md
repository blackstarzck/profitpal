# 기술 스택 (Tech Stack)

## 1. 개요
- 프로젝트: AI 투자 심의 위원회 "The War Room"
- 목적: 업비트 시장 단타(Scalping) 수익 포착
- 하드웨어: LG 그램 360 (연산은 Gemini API, 제어는 로컬)

## 2. 런타임 환경
- Python 3.10+: `asyncio.to_thread()` 지원 및 `google-genai` 패키지 호환성을 위한 최소 버전입니다.
- Node.js 18+: React 18 및 Vite 빌드 도구 실행을 위한 LTS 버전입니다.

## 3. Core 패키지 (Python)
| 패키지 | 버전 | 용도 | PRD 근거 |
|--------|------|------|----------|
| pyupbit | 0.2.x | 업비트 API (동기) | PRD §6 |
| google-genai | 1.x | Gemini AI 추론 엔진 | PRD §6 |
| pydantic | 2.x | 데이터 검증, 에이전트 I/O 스키마 | PRD §3 |
| aiosqlite | 0.20+ | 비동기 SQLite | PRD §5 |
| httpx | 0.27+ | 비동기 HTTP 클라이언트 | PRD §6 |
| fastapi | 0.110+ | 대시보드 백엔드 API | PRD §4 |
| uvicorn | 0.29+ | ASGI 서버 | PRD §4 |
| websockets | 12+ | 실시간 데이터 스트림 | PRD §4 |
| pandas | 2.x | OHLCV 데이터 처리 | PRD §2.1 |
| numpy | 1.26+ | 수치 계산 | PRD §2.1 |
| pandas-ta | 0.3.x | 기술 지표 (RSI, EMA, ATR) | PRD §2.1 |
| requests | 2.31+ | Kakao API 통신 | PRD §6 |
| pyTelegramBotAPI | 4.x | Telegram 백업 알림 | PRD §6 |
| python-dotenv | 1.x | 환경변수 로딩 | PRD §7 |

## 4. 프론트엔드 패키지 (Node.js)
| 패키지 | 버전 | 용도 |
|--------|------|------|
| react | 18.x | UI 프레임워크 |
| react-dom | 18.x | React DOM 렌더링 |
| antd | 5.x | UI 컴포넌트 라이브러리 (카드, 레이아웃, 테이블, 알림 등) |
| @ant-design/icons | 5.x | antd 아이콘 |
| zustand | 4.x | 경량 상태 관리 (WebSocket 데이터, 코인 상태, 에이전트 결정) |
| lightweight-charts | 4.x | TradingView 실시간 차트 |
| vite | 5.x | 빌드 도구 |
| typescript | 5.x | 타입 안전성 |

## 5. Dev/Optional 패키지
| 패키지 | 용도 |
|--------|------|
| pytest | 테스트 프레임워크 |
| pytest-asyncio | 비동기 테스트 |
| ruff | 린팅 및 포맷팅 |

## 6. pyupbit 비동기 처리 패턴
pyupbit 라이브러리는 내부적으로 `requests`를 사용하는 동기 방식입니다. 비동기 이벤트 루프가 멈추지 않도록 `asyncio.to_thread()`를 사용하여 별도 스레드에서 실행합니다.

```python
import asyncio
import pyupbit

async def get_ohlcv_async(ticker: str, interval: str = "minute5", count: int = 20):
    """pyupbit의 동기 함수를 비동기로 래핑"""
    return await asyncio.to_thread(pyupbit.get_ohlcv, ticker, interval=interval, count=count)

async def get_current_price_async(ticker: str):
    return await asyncio.to_thread(pyupbit.get_current_price, ticker)
```

## 7. Gemini SDK 마이그레이션 노트
기존 `google-generativeai` 패키지는 더 이상 사용하지 않습니다. 최신 `google-genai` v1.x 버전을 사용하며, Pydantic 모델을 통한 구조화된 JSON 출력을 활용합니다.

```python
from google import genai
from pydantic import BaseModel

client = genai.Client(api_key=API_KEY)
response = client.models.generate_content(
    model="gemini-1.5-flash",
    contents="분석 요청...",
    config=genai.types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=MyPydanticModel
    )
)
```

## 8. Zustand 상태 관리 패턴
WebSocket으로 수신하는 실시간 호가 데이터와 에이전트들의 의사결정 상태를 중앙 스토어에서 관리합니다. Ant Design 컴포넌트와 결합하여 반응형 UI를 구현합니다.

```typescript
import { create } from 'zustand'

interface TradingState {
  prices: Record<string, number>;
  decision: string;
  setPrice: (ticker: string, price: number) => void;
}

const useTradingStore = create<TradingState>((set) => ({
  prices: {},
  decision: 'WAIT',
  setPrice: (ticker, price) => 
    set((state) => ({ prices: { ...state.prices, [ticker]: price } })),
}))
```

## 9. 버전 호환성 매트릭스
| 구성 요소 | 호환 버전 | 비고 |
|-----------|-----------|------|
| Python | 3.10, 3.11, 3.12 | 3.13은 일부 패키지 미지원 가능성 있음 |
| Node.js | 18.x, 20.x | LTS 버전 권장 |
| SQLite | 3.35+ | Math functions 지원 필요 |

## 10. 하드웨어 제약 (LG Gram 360)
- CPU: Intel Core i7 (13th gen)
- RAM: 16GB
- 예상 메모리 사용량: Python 프로세스 약 300MB, React dev server 약 200MB, SQLite 약 50MB
- 권장 사항: 전체 시스템 메모리 사용량을 600MB 이내로 유지하여 쾌적한 환경을 보장합니다.

## 11. requirements.txt 내용
```text
pyupbit==0.2.33
google-genai==1.0.0
pydantic==2.6.4
aiosqlite==0.20.0
httpx==0.27.0
fastapi==0.110.0
uvicorn==0.29.0
websockets==12.0
pandas==2.2.1
numpy==1.26.4
pandas-ta==0.3.14b
requests==2.31.0
pyTelegramBotAPI==4.16.1
python-dotenv==1.0.1
pytest==8.1.1
pytest-asyncio==0.23.5
ruff==0.3.2
```

## 12. package.json 핵심 의존성
```json
{
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "antd": "^5.15.2",
    "@ant-design/icons": "^5.3.1",
    "zustand": "^4.5.2",
    "lightweight-charts": "^4.1.3"
  },
  "devDependencies": {
    "vite": "^5.1.6",
    "typescript": "^5.4.2"
  }
}
```
