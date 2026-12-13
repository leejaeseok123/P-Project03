# 제출용 음성 분석

일반 모드의 `/api/voice`는 실제 로컬 STT와 고정 A.X 분류기를 호출합니다.

```text
음성 업로드 → 파일·DB pending 저장 → 202 {id}
→ processing → faster-whisper 한국어 전사
→ 문장 순서대로 최근 3문장 A.X 입력 → 무경보/주의/비상
→ 문장별 점수·변화·최초 경고 위치와 결과 DB 저장 → completed
GET /api/result/{id} / GET /api/history?type=voice
```

## 설치·실행

프로젝트 루트에서 `uv`를 사용합니다. 백엔드/A.X와 STT는 별도 환경입니다.

```bash
uv sync --group dev
uv pip install --python .venv/bin/python -r backend/services/voice/requirements-model.txt
uv venv --python 3.12 .venv-stt
uv pip install --python .venv-stt/bin/python -r backend/services/voice/requirements-stt.txt
.venv/bin/python -m backend.api_server.main
```

`.venv-stt` 생성 시 프로젝트 Python 요구사항(3.14)과 다르다는 경고는 별도 STT 환경에 대한 것입니다.
A.X 공개 가중치와 Whisper small 가중치는 최초 사용 시 내려받습니다. classifier head·정책은
`models/voice/artifacts/submission_v1/`에 포함하며 `data/` 원본·실험 폴더가 없어도 실행 가능합니다.
joblib 아티팩트는 저장소에 포함된 신뢰할 수 있는 파일만 사용합니다.

- 기본 STT: `faster-whisper small`, 한국어, CPU/int8. CPU만으로 실행 가능.
- `VOICE_STT_PYTHON`: 별도 STT Python 경로. 미설정 시 `.venv-stt` 자동 탐색, 없으면 현재 Python 사용.
- `VOICE_STT_MODEL`: 모델명/로컬 경로, 기본 `small`.
- `VOICE_STT_DEVICE=cpu|cuda`, `VOICE_STT_COMPUTE_TYPE=int8|float16`.
- `VOICE_MODEL_DEVICE=cpu|mps|cuda`: A.X 장치. 미설정 시 자동 선택.
- `VOICE_STT_TIMEOUT_SECONDS`: STT 실행 제한, 기본 900초.
- 위 변수는 **셸 환경변수**로 지정합니다. 백엔드 `.env`의 일반 설정과 다릅니다.
- 음성 경로에는 `AI_SERVER_URL`이 필요 없습니다. URL/SMS 경로는 기존 동작 유지.
- `--mock true/false`는 데모 전용이며 실제 분석·저장을 생략합니다. 실제 확인 시 `--mock`을 쓰지 않습니다.

```bash
curl -X POST http://127.0.0.1:8000/api/voice -F 'file=@record.wav'
curl http://127.0.0.1:8000/api/result/<id>
curl 'http://127.0.0.1:8000/api/history?type=voice'
.venv/bin/python -m backend.services.voice.smoke_test record.wav --output /tmp/voice-smoke.json
.venv/bin/python -m pytest backend/test -q
```

실제 HTTP 클라이언트는 202 이후 결과를 반복 조회합니다. FastAPI TestClient는 백그라운드 작업 종료까지 기다립니다.
프론트엔드 `EXPO_PUBLIC_USE_MOCK=false`, `EXPO_PUBLIC_API_URL=<백엔드 주소>`를 설정해야 실제 API에 요청합니다.

## 고정 모델·결과

- `voice-learned-early-dual-v1`: 공개 A.X 인코더 고정 + 기존 선형 head + 조기 head + 행동 규칙.
- 새 인코더 파인튜닝 후보·LLM·교차검증 모델은 서비스에 연결하지 않습니다.
- 기존 텍스트 개발 평가 355통화(피싱153/정상202): 비상 TP150 / FN3 / FP19 / TN183, Recall98.04%.
- 위 수치는 STT를 포함한 실제 음성 종단 정확도가 아닙니다. 기존 test 반복 열람에 따른 한계가 있습니다.
- `details`: `mock=false`, 전사·세그먼트·`sentence_results`·`first_attention_step`·`first_emergency_step`.
- `sentence_results`: 문장·최근 입력·점수·delta·누적 경고 단계. 현재까지 본 문장만 사용.
- 무경보=`unknown`, 주의=`medium`, 비상=`high`. 무경보는 안전 판정이 아닙니다.
- 점수는 보정된 확률이 아니며 행동 규칙이 점수와 별도로 단계를 올릴 수 있습니다.
- STT 문장 경계·오인식은 판별 결과에 영향을 줍니다. 실제 통화 가로채기나 실시간 STT 스트리밍은 구현하지 않습니다.
- 세그먼트 종료 시각은 문장 음성의 정확한 종료 시각/실제 탐지 지연이 아닙니다.
- 전사 실패·무음·모델 오류는 `failed`로 저장하며 mock/정상 판정으로 대체하지 않습니다.
- 분석은 API 프로세스 내 백그라운드 작업, 한 번에 한 음성 분석입니다. 재시도 큐·프로세스 재시작 복구는 없습니다.


## 실시간 음성 위험 분석

`POST /api/voice/chunk`는 기존 음성 WebSocket의 확정 전사문을 받으면
통화별 A.X 판별 상태에 새 문장만 추가합니다. 전사문은 판별 완료 전에 먼저 반환할 수 있고,
응답을 잠깐 열어 두어 다음 업로드까지 기다리지 않고 전사·판별 결과를 전달합니다.
그동안 다음 음성 업로드는 계속 진행하며, `is_last=true`에서는 남은 전사와 판별 완료를 기다립니다.
음성 인식 또는 판별 실패는 502, 종료 대기 시간 초과는 504입니다.

응답은 `{ "text": 새 전사문 또는 null, "analysis": 분석 객체 또는 null, "finished": boolean }`입니다.
`analysis`에는 `revision`, 누적 `transcript`, `risk_level`, `score`, `alert_stage`,
`alert_label`, `sentence_count`, `model_version`, 최초 경보 문장 번호와 `recommendation`이 들어갑니다.
앱은 더 큰 `revision`의 스냅샷만 적용해야 응답 순서가 바뀌어도 이전 결과로 돌아가지 않습니다.
점수는 보정된 사기 확률이 아니며 무경보는 안전 판정이 아닙니다.

실시간 경로는 확정된 발화 단위로 분석합니다. STT 발화 확정과 다음 업로드까지 지연이 있으며,
통화 음성을 직접 가로채는 기능은 아닙니다. 현재 앱 마이크로 들어온 소리를 분석합니다.
세션은 백엔드 프로세스 메모리에 있으므로 단일 worker로 실행해야 하며,
이 경로의 전사·판별 결과는 DB 이력에 저장하지 않습니다.
녹음 파일 업로드의 `GET /api/result/{id}` 흐름과는 별도입니다.

### GPU 판정 서버를 사용하는 노트북 구성

`VOICE_RISK_URL=http://127.0.0.1:8003/internal/voice/risk`를 셸 환경변수로 지정하면
로컬 A.X 호출 대신 GPU worker(8005)로 중계합니다. 인코더·head·단계 정책은 그대로입니다.
URL/SMS API의 8003 포트와 ASR의 8001 포트를 SSH로 연결하며, 8005는 GPU 내부에서만 사용합니다.
HTTP 클라이언트는 백엔드 시작 시 준비해서 재사용하고, 음성 WebSocket은 자동 프록시 검색을 생략합니다.
GPU 판정 실패는 `risk_error`로 표시하고 전사는 유지합니다. 정상/안전 결과로 대체하지 않습니다.
`VOICE_RISK_URL`이 없으면 위의 로컬 A.X 경로와 실패 시 502 동작을 유지합니다.

기존 `analysis`/`finished` 응답을 유지하며, 앱 연결을 위해 `utterances`와 최상위
`score`/`alert_stage`/`risk_utterance_id`/`analysis_status`도 제공합니다.
원격 worker가 최초 경보 위치·문장 수를 제공하지 않는 이전 버전이면 해당 추적 필드는 null입니다.
실행·추가 의존성은 [음성 서버 설명](../../../llm/voice/README.md#submitted-voice-model-integration)을 참고하세요.

검증: `.venv/bin/python -m pytest backend/test -q`
