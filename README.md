# P-Project03 - 피싱주의보

문자·URL·통화 내용에서 피싱 위험을 분석하는 앱이다. React Native 앱과 FastAPI 백엔드를 사용하며, 음성은 Qwen3-ASR로 전사한 뒤 A.X 기반 모델로 위험을 판정한다.

| 경로 | 역할 |
|---|---|
| `frontend/mobile` | Expo 모바일 앱 |
| `backend/api_server` | 분석 요청·결과·이력 API |
| `models/sms`, `models/url` | 문자·URL 피싱 탐지 |
| `models/voice_stt` | 음성 전사 |
| `models/voice` | A.X 기반 피싱 판별 |

## 코드 읽는 순서

| 기능 | 코드 흐름 |
|---|---|
| 문자 | [문자 입력 화면](frontend/mobile/src/app/sms.tsx) → [분석 API](backend/api_server/api/analysis.py) → [AI 호출](backend/api_server/ai_client.py) → [문자 모델](models/sms/sms_service.py) |
| URL | [URL 입력 화면](frontend/mobile/src/app/url.tsx) → [분석 API](backend/api_server/api/analysis.py) → [URL 서비스](models/url/service.py) → [모델 실행](models/url/model_runtime.py) |
| 실시간 통화 | [실시간 통화 화면](frontend/mobile/src/app/live.tsx) → [음성 조각 중계](backend/api_server/api/voice_chunk.py) → [음성 전사 서버](models/voice_stt/app.py) → [통화 위험도 분석](models/voice/risk_service.py) |

- **문자**는 글자 패턴을 TF-IDF로 수치화해 로지스틱 회귀로 분류하며, 의심 유형에 해당하는 키워드를 결과에 함께 제공한다.
- **URL**은 주소 문자열의 구조와 미리 저장한 Tranco 도메인 순위로 특징을 만든다. XGBoost로 점수를 계산하는 동안 대상 사이트에 접속하지 않는다. 학습과 평가 방법은 [URL 모델 README](models/url/README.md)에서 확인할 수 있다.
- **실시간 통화**는 앱이 보낸 음성을 백엔드에서 WebSocket으로 전사 서버에 중계한다. 확정된 전사문을 먼저 반환하고, A.X 기반 판별 결과가 준비되면 앱의 위험 단계를 갱신한다.


## 실행 준비

Python 3.13, Node.js·npm을 사용한다. 아래 Python 명령은 저장소 루트에서, 각 서버는 별도 터미널에서 실행한다. GPU 모델은 별도 CUDA 환경을 사용한다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/api_server/requirements.txt
```

## 프로젝트 구조 · README 위치

```text
P-Project03/
├── README.md                 # 프로젝트 소개·전체 실행 방법
├── backend/
│   ├── README.md             # 백엔드 실행·데모 모드
│   ├── api_server/           # REST API·분석 이력 저장
│   │   └── docs/             # API·AI 연동 가이드
│   └── services/voice/       # 음성 분석 연결
├── frontend/mobile/          # Expo 앱 (실행 방법은 루트 README 참고)
├── models/
│   ├── README.md             # AI 서비스 구성·실행
│   ├── sms/README.md         # 문자 탐지 모델·평가
│   ├── url/README.md         # URL 탐지 모델·설정·평가
│   ├── voice_stt/README.md   # STT 전사 비교·실행
│   └── voice/README.md       # A.X 판별 모델·성능·실행
├── data/                     # 데이터
└── docs/                     # 보고서·발표 자료·개발 기록
```

## 1. 백엔드

```bash
cp backend/api_server/.env.example backend/api_server/.env
python -m backend.api_server.main --host 0.0.0.0 --port 8000 --reload
```

기본 DB는 SQLite이며 별도 DB 서버가 필요 없다. API 문서는 <http://127.0.0.1:8000/docs>에서 확인한다.
AI 서버 없이 화면을 확인하려면 실행 명령에 `--mock true`(피싱) 또는 `--mock false`(정상)를 추가한다.

## 2. 프론트엔드

`frontend/mobile/.env`에 앱에서 접근할 백엔드 주소를 작성한다.

```dotenv
EXPO_PUBLIC_API_URL=http://192.168.0.10:8000
EXPO_PUBLIC_USE_MOCK=false
```

실제 기기는 PC의 LAN IP, Android 에뮬레이터는 `http://10.0.2.2:8000`을 사용한다.

```bash
cd frontend/mobile
npm ci
npm run android
```

Expo 개발 서버만 시작하려면 `npm start`, 웹은 `npm run web`을 사용한다.

## 3. 문자·URL AI 서버

```bash
python -m pip install -r models/url/requirements-final.txt
python -m pip install "scikit-learn==1.9.0" joblib pandas
python -m models.url.setup_final_model
python -m uvicorn models.app:app --host 127.0.0.1 --port 8003
```

URL 순위 데이터는 최초 설정 시 한 번 다운로드한다. 문자·URL 모델은 저장소에 포함되어 있다.

## 4. 음성 STT

CUDA·PyTorch·Qwen ASR 의존성이 준비된 환경에서 모델을 미리 다운로드한 뒤 실행한다.

```bash
hf download Qwen/Qwen3-ASR-1.7B-hf --revision bcd2b5b7f32b480ab5790554cfa8347f246a14f3
python -m pip install -r models/voice_stt/requirements-server.txt
python -m uvicorn models.voice_stt.app:app --host 127.0.0.1 --port 8001 --workers 1
```

## 5. A.X 음성 판별 서버

별도 GPU 환경에서 실행한다. A.X 인코더는 최초 실행 시 다운로드한다.

```bash
python -m pip install -r backend/api_server/requirements.txt -r models/voice/requirements.txt -r models/voice/requirements-risk.txt
VOICE_MODEL_DEVICE=cuda python -m uvicorn models.voice.risk_app:app --host 127.0.0.1 --port 8005
```

백엔드 `.env.example`은 STT를 8001, 문자·URL 및 음성 판정 프록시를 8003으로 연결한다. AI 서버가 원격 GPU에 있다면 로컬 8001·8003 포트를 SSH로 포워딩한다. 8003 서버는 같은 GPU 호스트의 8005 판별 서버와 통신한다.
