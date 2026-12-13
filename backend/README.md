# Backend

서로 다른 역할의 프로젝트를 하위 디렉터리로 구분합니다.

```text
backend/
├── api_server/  # FastAPI REST API 서버
└── services/    # AI 모델·추론 코드
    └── url/
```

프로젝트 루트에서 실행합니다.

```bash
.venv/bin/python -m backend.api_server.main --reload
```

음성·문자·URL 프론트엔드 데모는 `--mock true`(피싱) 또는 `--mock false`(정상)로 실행합니다.
옵션을 생략하면 일반 모드입니다.

```bash
.venv/bin/python backend/api_server/main.py --mock true --reload
# 정상 시나리오
.venv/bin/python backend/api_server/main.py --mock false --reload
```

각 POST 요청은 아래 고정 ID와 `pending`을 반환합니다.

| 유형 | Endpoint | Mock UUID |
|---|---|---|
| 문자 | `/api/sms` | `550e8400-e29b-41d4-a716-446655440000` |
| URL | `/api/url` | `550e8400-e29b-41d4-a716-446655440001` |
| 음성 | `/api/voice` | `550e8400-e29b-41d4-a716-446655440002` |

해당 ID로 `GET /api/result/{id}`를 호출하면 유형별 `completed` 결과가 반환됩니다.
`true`는 `high`·점수 `0.92`, `false`는 `low`·점수 `0.08`이며 입력 내용과 관계없는 고정 예시입니다.
기존 입력 검증은 유지하며 mock 요청의 입력·파일·결과는 저장하지 않습니다.
이력 조회에도 mock 결과가 추가되지 않습니다.
시작 로그의 `Mock mode: phishing`, `normal`, `disabled`로 모드를 확인할 수 있습니다.
`--host`, `--port`로 주소와 포트를 지정할 수 있습니다.

Swagger: http://127.0.0.1:8000/docs

엔드포인트별 호출 방법과 응답 예시는 [REST API 호출 가이드](api_server/API.md)를 참고하세요.

## AI 호출과 실시간 전사 중계

[AI 호출 코드](api_server/ai_client.py)는 분석 요청을 AI 서버에 전달합니다. 실시간 통화에서는 [음성 중계 코드](api_server/api/voice_chunk.py)가 앱에서 받은 음성 조각을 WebSocket으로 전사 서버에 보냅니다. 자동 프록시 탐색으로 생기는 연결 지연을 줄이기 위해 서버에 직접 연결합니다. 전사문이 확정되면 위험도 분석보다 먼저 앱에 전달할 수 있으며, 결과를 기다리는 동안에도 다음 음성 조각을 받을 수 있습니다.
