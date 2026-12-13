# AI 모델 및 추론 서비스

기존 `llm/` 코드를 `models/`로 통합했습니다. 저장소 루트에서 실행합니다.

- `app.py`, `schemas.py`: URL·SMS 통합 API 및 음성 위험도 프록시
- [sms/](sms/README.md): 스미싱 모델·데이터·추론
- [url/](url/README.md): URL 모델·특징 추출·학습·평가
- [voice_stt/](voice_stt/README.md): Qwen3-ASR 음성 전사 서버·마이크 클라이언트
- [voice/](voice/README.md): A.X 기반 피싱 판별 모델·위험도 API

통합 AI 서버:

```bash
python -m uvicorn models.app:app --host 127.0.0.1 --port 8003
```

음성 전용 서버는 `models.voice_stt.app:app`, 음성 위험도 워커는
`models.voice.risk_app:app`을 사용합니다. 의존성과 설정은 각 폴더의 README를 참고하세요.

`url/evaluation/`의 JSON은 과거 실행 당시의 경로와 해시를 보존한 평가 기록입니다.
기록에 등장하는 `llm/` 경로는 현재 `models/` 아래에 있습니다.

## GPU AI 서버 연결

[통합 API](app.py)는 8003번 포트에서 백엔드의 분석 요청을 받습니다. 원격 GPU에서 실행하는 경우 로컬 백엔드는 SSH 포트 포워딩으로 8003번 분석 API와 8001번 음성 전사 서버에 연결합니다. 통화 위험도 요청은 [음성 프록시](voice/risk_proxy.py)를 통해 GPU 호스트 안의 8005번 판별 서버로 전달됩니다.
