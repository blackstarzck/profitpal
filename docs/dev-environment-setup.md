# 개발 환경 설정 가이드 (Dev Environment Setup)

## 1. 사전 요구사항
- Python 3.10+ (`python --version`)
- Node.js 18+ (`node --version`)
- Git
- LG Gram 360 권장: Windows 전원 옵션 -> 고성능 모드

## 2. 프로젝트 클론 및 Python 가상환경
```bash
git clone <repo-url>
cd profitpal
python -m venv venv
.\venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

## 3. 프론트엔드 설정
```bash
cd frontend
npm install
npm run dev  # Vite 개발 서버
```
주요 패키지: react, antd, zustand, lightweight-charts, vite, typescript

## 4. 환경변수 설정
### 4.1 .env.example 전체 내용
```env
# === Upbit API (PRD §7.1) ===
UPBIT_ACCESS_KEY=your_access_key_here
UPBIT_SECRET_KEY=your_secret_key_here

# === Google Gemini API (PRD §7.1) ===
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-1.5-flash

# === CryptoPanic API ===
CRYPTOPANIC_AUTH_TOKEN=your_token_here

# === CryptoQuant API (온체인 고래 추적) ===
CRYPTOQUANT_API_KEY=your_api_key_here

# === Kakao API (PRD §7.1) ===
KAKAO_REST_API_KEY=your_rest_api_key_here
KAKAO_REDIRECT_URI=http://localhost:8000/kakao/callback
KAKAO_ACCESS_TOKEN=
KAKAO_REFRESH_TOKEN=

# === Telegram API (백업 -> D7) ===
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here

# === 시스템 설정 ===
TRADING_MODE=paper
INITIAL_CAPITAL=1000000
MAX_POSITION_PCT=0.2
COIN_COUNT=5
COIN_REFRESH_INTERVAL=3600
ATR_PERIOD=14
CANDLE_INTERVAL=5
```

### 4.2 API 키 발급 가이드
각 API별 URL과 단계 설명:
- Upbit: https://upbit.com/mypage/open_api_management
  -> [자산조회, 주문, 시세조회] 권한 체크
- Gemini: https://aistudio.google.com/app/apikey
- CryptoPanic: https://cryptopanic.com/developers/api/
- CryptoQuant: https://cryptoquant.com/settings/api (Professional 플랜 이상 필요)
- Kakao: https://developers.kakao.com/
  -> 내 애플리케이션 -> REST API 키
- Telegram: @BotFather -> /newbot -> 토큰 복사

## 5. 데이터베이스 초기화
```bash
python -c "import sqlite3; conn = sqlite3.connect('profitpal.db'); conn.executescript(open('persistence/schema.sql').read()); print('DB initialized')"
```

## 6. Kakao OAuth2 초기 인증 (1회)
Step 1: 브라우저에서 인증 URL 열기
```
https://kauth.kakao.com/oauth/authorize?client_id={REST_API_KEY}&redirect_uri={REDIRECT_URI}&response_type=code
```
Step 2: 리다이렉트된 URL에서 code 파라미터 복사
Step 3: 토큰 발급 스크립트 실행
```python
import requests
response = requests.post('https://kauth.kakao.com/oauth/token', data={
    'grant_type': 'authorization_code',
    'client_id': 'YOUR_REST_API_KEY',
    'redirect_uri': 'http://localhost:8000/kakao/callback',
    'code': 'YOUR_AUTH_CODE'
})
tokens = response.json()
# access_token, refresh_token을 .env에 저장
```
이후 자동 갱신됨 (-> API Spec §6.1)

## 7. 설정 검증 스크립트 (verify_setup.py)
```python
# verify_setup.py: 전체 환경 검증
# 검증 항목 9개:
# 1. Python 버전 >= 3.10 -> OK/FAIL
# 2. 필수 패키지 import -> OK/FAIL per package
# 3. Upbit API (get_market_all) -> OK/FAIL
# 4. Gemini API (간단 generate) -> OK/FAIL
# 5. CryptoPanic 연결 -> OK/FAIL
# 6. CryptoQuant 연결 -> OK/FAIL
# 7. Kakao 토큰 유효성 -> OK/FAIL
# 8. Telegram 봇 연결 -> OK/FAIL
# 9. SQLite DB 테이블 확인 -> OK/FAIL

# 예상 출력:
# ✅ [1/9] Python 3.11.5
# ✅ [2/9] 필수 패키지 14/14 설치됨
# ✅ [3/9] Upbit API 연결 성공 (마켓 302개)
# ✅ [4/9] Gemini API 연결 성공
# ✅ [5/9] CryptoPanic 연결 성공
# ✅ [6/9] CryptoQuant 연결 성공
# ✅ [7/9] Kakao 토큰 유효
# ✅ [8/9] Telegram 봇 연결 성공
# ✅ [9/9] SQLite DB 테이블 5개 확인
#
# 🎉 9/9 checks passed. Ready to run!
```

## 8. 첫 실행
```bash
python main.py  # Paper Trading 모드
```
예상 출력:
```
[INFO] 환경 로드 완료 (paper 모드)
[INFO] SQLite DB 연결 (WAL 모드)
[INFO] Upbit WebSocket 연결...
[INFO] 코인 선정: KRW-BTC, KRW-ETH, KRW-XRP, KRW-SOL, KRW-DOGE
[INFO] 감시 시작 (5분 주기)
[INFO] FastAPI 대시보드: http://localhost:8000
```

## 9. 트러블슈팅 FAQ
### Q1: Windows에서 pyupbit 설치 오류
-> pip install --upgrade pip && pip install pyupbit

### Q2: Gemini API 429 에러
-> 요청 간격 늘리기. 15 RPM 초과하지 않도록 확인

### Q3: Kakao 토큰 만료
-> refresh_token으로 재발급. 60일 초과 시 §6 재인증

### Q4: LG Gram 발열
-> COIN_REFRESH_INTERVAL을 7200(2시간)으로 증가, CANDLE_INTERVAL을 15로 증가
