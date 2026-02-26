# UX/UI 디자인 가이드 (UX/UI Design Guide)

## 1. 디자인 철학
- 트레이딩 워룸(War Room): 군사 작전실과 사이버펑크 미학의 결합
- 정보 밀도 극대화, 시각적 계층 구조 강조
- 다크 테마 전용 (라이트 테마 미지원)
- **UI 프레임워크: Ant Design (antd)**: ConfigProvider로 다크 테마 커스터마이징
- **상태 관리: Zustand**: 실시간 WebSocket 데이터를 스토어로 관리

## 2. antd 테마 설정
```typescript
// theme/warRoomTheme.ts
import { ThemeConfig } from 'antd';

export const warRoomTheme: ThemeConfig = {
  token: {
    colorPrimary: '#00d4ff',
    colorBgBase: '#0a0a0f',
    colorBgContainer: '#1a1a2e',
    colorBorder: '#16213e',
    colorText: '#e0e0e0',
    colorTextSecondary: '#888',
    borderRadius: 8,
    fontFamily: "'JetBrains Mono', 'Pretendard', monospace",
  },
  components: {
    Card: {
      colorBgContainer: '#1a1a2e',
      colorBorderSecondary: '#16213e',
    },
  },
};
```

## 3. 컬러 팔레트
### 3.1 기본 색상
| 용도 | 색상 | HEX | antd token |
|------|------|-----|-----------|
| 배경 | 거의 검정 | #0a0a0f | colorBgBase |
| 표면 (카드) | 다크 네이비 | #1a1a2e | colorBgContainer |
| 테두리 | 진한 남색 | #16213e | colorBorder |

### 3.2 시맨틱 색상
| 의미 | 색상 | HEX |
|------|------|-----|
| 매수 (Buy) | 네온 그린 | #00ff88 |
| 매도 (Sell) | 네온 레드 | #ff0055 |
| 보유 (Hold) | 앰버 | #ffa500 |
| 정보 | 사이안 | #00d4ff |
| 경고 | 오렌지 | #ff6600 |

### 3.3 AI 에이전트 고유 색상
| 에이전트 | 색상 | HEX | 이모지 |
|---------|------|-----|-------|
| ChartAnalyst | 사이안 | #00d4ff | 🔵 |
| NewsSentinel | 퍼플 | #bf00ff | 🟣 |
| WhaleWatcher | 그린 | #00ff88 | 🟢 |
| Chairman | 골드 | #ffd700 | 🟡 |

### 3.4 글로우 효과
- 매수: `box-shadow: 0 0 15px #00ff88, 0 0 30px #00ff8844`
- 매도: `box-shadow: 0 0 15px #ff0055, 0 0 30px #ff005544`

## 4. 타이포그래피
| 용도 | 폰트 | 크기 |
|------|------|------|
| 코드/데이터 | JetBrains Mono | 12px |
| 본문 | Pretendard | 14px |
| 제목 | Pretendard | 18px |
| 코인 가격 | JetBrains Mono | 24px |
| 전략 팝업 | Pretendard | 36px |

## 5. 레이아웃 설계
### 5.1 전체 그리드
antd Layout + Row/Col 기반:

┌─────────────────────────────────────┐
│        전략 강조 구역 (팝업 카드)         │  ← 매수/매도 시에만 노출
├──────┬──────┬──────┬──────┬──────┤
│코인1  │코인2  │코인3  │코인4  │코인5  │  ← antd Card 5개 (Col span=4~5)
├──────┴──────┴──────┴──────┴──────┤
│            토론 실시간 피드             │  ← 터미널 스타일 (antd Card 내부)
└─────────────────────────────────────┘

```tsx
<ConfigProvider theme={warRoomTheme}>
  <Layout style={{ minHeight: '100vh', background: '#0a0a0f' }}>
    <StrategyPopup />
    <Row gutter={[12, 12]}>
      {coins.map(coin => (
        <Col span={4} key={coin.symbol}>
          <CoinCard coin={coin} />
        </Col>
      ))}
    </Row>
    <DebateFeed />
  </Layout>
</ConfigProvider>
```

### 5.2 최소 1280px 너비 (LG Gram 기준)

## 6. 컴포넌트 상세

### 6.1 CoinCard (코인 슬롯 카드)
- antd Card 컴포넌트 기반
- 데이터: 코인명, 현재가, 24h 변동률, AI 심리 신호등
- 신호등: antd Badge + 커스텀 색상 (Buy=#00ff88, Hold=#ffa500, Sell=#ff0055)
- 미니 차트: Lightweight Charts sparkline (Phase 2)
- 크기: 약 240px × 180px

### 6.2 DebateFeed (토론 피드)
- antd Card 내부에 터미널 스타일 영역 구성
- 검정 배경, JetBrains Mono 폰트 사용
- 에이전트별 antd Tag 컴포넌트: 
  - <Tag color="#00d4ff">차트🔵</Tag>
  - <Tag color="#bf00ff">뉴스🟣</Tag>
  - <Tag color="#00ff88">고래🟢</Tag>
  - <Tag color="#ffd700">의장🟡</Tag>
- 자동 스크롤 기능, 최대 50줄 유지

### 6.3 StrategyPopup (전략 강조)
- antd Modal 또는 고정 위치 div 사용
- 트리거: Chairman의 buy/sell 결정 시 발생
- 코인명, 액션, 진입가, 손절가 표시 (가장 큰 폰트 36px)
- 네온 글로우 효과와 30초 후 자동 소멸
- antd Button으로 "확인" 동작 수행

### 6.4 PriceChart (실시간 차트)
- Lightweight Charts 캔들스틱 (5분봉) 사용
- EMA 오버레이 2개 적용 (short=9, long=21)
- 하단에 볼륨 히스토그램 배치

## 7. Zustand 스토어 구조
```typescript
// stores/useCoinStore.ts
interface CoinState {
  coins: CoinData[];
  selectedCoin: string | null;
  updateCoin: (symbol: string, data: Partial<CoinData>) => void;
  setCoins: (coins: CoinData[]) => void;
}

// stores/useDebateStore.ts
interface DebateState {
  messages: DebateMessage[];
  addMessage: (msg: DebateMessage) => void;
  clearOld: () => void;  // 50줄 초과 시 정리
}

// stores/useDecisionStore.ts
interface DecisionState {
  latestDecision: ChairmanDecision | null;
  showPopup: boolean;
  setDecision: (d: ChairmanDecision) => void;
  dismissPopup: () => void;
}
```

## 8. 시각 효과
### 8.1 화면 테두리 점멸
```css
@keyframes neon-pulse-green {
  0%, 100% { box-shadow: 0 0 5px #00ff88; }
  50% { box-shadow: 0 0 20px #00ff88, 0 0 40px #00ff8844; }
}
@keyframes neon-pulse-red {
  0%, 100% { box-shadow: 0 0 5px #ff0055; }
  50% { box-shadow: 0 0 20px #ff0055, 0 0 40px #ff005544; }
}
@keyframes fade-in-up {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
```

## 9. MVP vs Phase 2
| 구분 | 범위 |
|------|------|
| **MVP** | 5개 CoinCard, DebateFeed, StrategyPopup (기능 중심) |
| **Phase 2** | 글로우 효과, 화면 점멸, 미니 차트, sparkline, 애니메이션 |
