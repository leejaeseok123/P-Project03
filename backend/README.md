# Backend

서로 다른 역할의 프로젝트를 하위 디렉터리로 구분합니다.

```text
backend/
├── api_server/  # FastAPI REST API 서버
└── services/    # AI 모델·추론 코드
    └── url/
```

루트의 기존 공용 환경을 사용하며 프로젝트 루트에서 실행합니다.

```bash
.venv/bin/python -m uvicorn main:app --app-dir backend/api_server --reload --reload-dir backend/api_server
```

Swagger: http://127.0.0.1:8000/docs

엔드포인트별 호출 방법과 응답 예시는 [REST API 호출 가이드](api_server/API.md)를 참고하세요.

현재는 분석 요청 접수·파일 저장·결과 및 이력 조회를 제공합니다.
AI 서버 호출과 자동 분석 처리는 아직 없으며, 새 요청은 `pending` 상태로 저장됩니다.
분석 결과 필드는 null 또는 빈 목록·객체로 반환됩니다. 업로드된 음성은 후속 처리를 위해 보관합니다.

기본 DB는 `api_server/storage/backend.db`의 SQLite입니다.
`api_server/.env`의 `DATABASE_URL`로 PostgreSQL 연결을 지정할 수 있고,
`UPLOAD_DIR`, `MAX_UPLOAD_BYTES`로 업로드 위치·크기 제한을 설정합니다.
API 계약은 [docs/SPEC.md](../docs/SPEC.md)를 참고하세요.

```bash
cd backend/api_server
../../.venv/bin/python -m pytest tests -q
```
