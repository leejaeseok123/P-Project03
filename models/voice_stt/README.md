# 음성 전사 (STT)

**Qwen3-ASR 1.7B**로 음성을 텍스트로 변환한다.

## 모델별 전사 예시

동일 음성에 대한 전사 결과다.

| 모델 | 전사 결과 |
|---|---|
| Whisper large-v3 + VAD | “전국적으로는 수백 명 가까이 연루가 된 대형금융정보입니다. 이 사건입니다.” |
| **Qwen3-ASR 1.7B (채택)** | “전국적으로는 수백 명 가까이 연루가 된 더 **대형 금융 사기 사건**입니다.” |

이 사례에서 Qwen은 **‘금융 사기 사건’이라는 핵심 표현을 보존**하여 후속 피싱 분석에 필요한 문맥을 더 명확하게 전달했다. 직접 듣고 비교한 사례를 채택 근거로 활용했으며, 정답 전사 기반의 정량 평가는 수행하지 않았다.

## 실행

기존 CUDA·Qwen ASR 환경에서 저장소 루트를 기준으로 실행한다.
모델은 로컬 캐시 또는 `VOICE_MODEL_PATH` 경로에 미리 준비해야 한다.

```bash
python -m pip install -r models/voice_stt/requirements-server.txt
python -m uvicorn models.voice_stt.app:app --host 127.0.0.1 --port 8001 --workers 1
```

마이크 클라이언트:

```bash
python -m pip install -r models/voice_stt/requirements-client.txt
python -m models.voice_stt.client --seconds 60
```

## WebSocket protocol v1

`/internal/voice/stream`에 연결하고 `start` → `ready` 수신 → 바이너리 PCM 전송 → `stop` 순서로 사용한다.
입력은 16 kHz·모노·16비트 little-endian PCM이며, 확정된 구간의 전사를 `transcript`로 반환한다.
