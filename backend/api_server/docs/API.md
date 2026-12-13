# REST API 호출 가이드

현재 구현 기준으로 요청 방식과 응답 형식을 정리합니다.

- 기본 주소: `http://localhost:8000`
- Swagger UI: <http://localhost:8000/docs>
- 인증 헤더: 필요 없음
- 응답 형식: JSON
- Set `AI_SERVER_URL` to enable URL/SMS analysis. Without it, URL/SMS requests remain `pending`. Voice uses the local analyzer.
- 음성·문자·URL mock 데모는 `--mock true`(피싱), `--mock false`(정상)로 실행합니다.

## 엔드포인트 목록

| Method | Endpoint | 기능 | 성공 상태 |
|---|---|---|---|
| GET | `/health` | API 프로세스 상태 확인 | 200 |
| POST | `/api/sms` | 문자 분석 요청 접수 | 202 |
| POST | `/api/url` | URL 분석 요청 접수 | 202 |
| POST | `/api/voice` | 음성 파일 분석 요청 접수 | 202 |
| GET | `/api/result/{id}` | 분석 상태·결과 조회 | 200 |
| GET | `/api/history` | 분석 이력 조회 | 200 |

## 1. 서버 상태 확인

`GET /health`

요청 본문 없이 호출합니다. DB나 AI 서버의 연결 상태는 검사하지 않습니다.

```bash
curl http://localhost:8000/health
```

응답: **200 OK**

```json
{
  "status": "ok"
}
```

## 2. 문자 분석 요청 접수

`POST /api/sms`

요청 헤더: `Content-Type: application/json`

| 필드 | 타입 | 필수 | 조건 |
|---|---|---|---|
| text | string | 예 | 양끝 공백 제거 후 1~10,000자 |

```bash
curl -X POST http://localhost:8000/api/sms \
  -H 'Content-Type: application/json' \
  -d '{"text":"엄마 나 폰 고장났어. 송금해줘"}'
```

응답: **202 Accepted**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending"
}
```

일반 모드의 `id`는 서버가 생성한 요청별 UUID입니다. 실제 조회에는 접수 응답에서 받은 값을 사용합니다.
mock 모드의 고정 UUID는 아래 mock 데모 설명을 참고하세요.

## 3. URL 분석 요청 접수

`POST /api/url`

요청 헤더: `Content-Type: application/json`

| 필드 | 타입 | 필수 | 조건 |
|---|---|---|---|
| url | string | 예 | HTTP 또는 HTTPS URL, 최대 8,192자 |

```bash
curl -X POST http://localhost:8000/api/url \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com"}'
```

응답: **202 Accepted**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440001",
  "status": "pending"
}
```

## 4. 음성 분석 요청 접수

`POST /api/voice`

요청 형식: `multipart/form-data`

| 필드 | 타입 | 필수 | 조건 |
|---|---|---|---|
| file | File | 예 | WAV·MP3·M4A 확장자, 빈 파일 불가, 기본 최대 20 MiB |

```bash
curl -X POST http://localhost:8000/api/voice \
  -F 'file=@record.wav'
```

`curl -F`가 multipart 헤더와 boundary를 설정합니다. 필드 이름은 `file`이어야 합니다.
파일 크기 제한은 `MAX_UPLOAD_BYTES` 설정으로 변경할 수 있습니다.
확장자·빈 파일·크기를 검사하고 파일을 보관한 뒤, 백그라운드에서 로컬 `analyze_voice()`를 호출합니다.
일반 모드에서는 로컬 faster-whisper STT와 고정 A.X 모델을 실행하고 문장별 점수·변화·경고 단계를 저장합니다.
반환 결과를 검증하여 DB에 `completed`로 저장하고, 예외·잘못된 반환값은 `failed`로 저장합니다.
실제 분석 환경 설치·실행 방법은 [음성 분석 연결](VOICE_INTEGRATION.md)을 참고하세요.

응답: **202 Accepted**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440002",
  "status": "pending"
}
```

### 음성·문자·URL mock 데모

프로젝트 루트에서 실행합니다. `--mock`을 생략하면 일반 모드입니다.

```bash
# 피싱 시나리오 (음성·문자·URL 공통)
.venv/bin/python backend/api_server/main.py --mock true --reload
# 정상 시나리오
.venv/bin/python backend/api_server/main.py --mock false --reload
```

두 mock 시나리오 모두 분석 POST는 HTTP 202와 `{"id":"고정 UUID","status":"pending"}`을 반환합니다.

| Endpoint | Mock UUID |
|---|---|
| `/api/sms` | `550e8400-e29b-41d4-a716-446655440000` |
| `/api/url` | `550e8400-e29b-41d4-a716-446655440001` |
| `/api/voice` | `550e8400-e29b-41d4-a716-446655440002` |

요청 본문 형식과 입력 검증은 일반 모드와 동일합니다. 음성 접수 응답 예시:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440002",
  "status": "pending"
}
```

이후 아래 주소를 조회하면 HTTP 200과 `completed` 상태의 mock 분석 결과를 반환합니다.

```bash
curl http://localhost:8000/api/result/550e8400-e29b-41d4-a716-446655440002
```

| 필드 | `--mock true` | `--mock false` |
|---|---|---|
| type | `voice` | `voice` |
| status | `completed` | `completed` |
| risk_level | `high` | `low` |
| score | `0.92` | `0.08` |
| summary | 보이스피싱 의심 | 보이스피싱 징후가 발견되지 않았습니다. |
| reasons | `["기관 사칭", "송금 요구"]` | `[]` |
| recommendation | 송금을 중단하고 해당 기관에 직접 확인하세요. | 분석 결과는 참고용이며, 금전·개인정보 요구는 별도로 확인하세요. |

음성 mock의 `details`는 `{}`입니다. 모든 유형의 공통 필드는 `error: null`,
`created_at: "2026-12-01T01:00:00Z"`, `updated_at: "2026-12-01T01:00:03Z"`입니다.
문자 결과는 `type: "sms"`, URL 결과는 `type: "url"`이며 위험도·점수·상태는 위 표와 같습니다.

| 유형 | `--mock true` 요약 | `--mock false` 요약 |
|---|---|---|
| 문자 | 스미싱 의심 | 스미싱 징후가 발견되지 않았습니다. |
| URL | 피싱 URL 의심 | 피싱 URL 징후가 발견되지 않았습니다. |

문자의 피싱 mock은 `reasons: ["택배·배송 사칭", "외부 링크 접속 유도"]`와 다음 `details`를 반환합니다.

```json
{
  "urls": ["https://delivery-check.example/confirm"],
  "suspicious_texts": ["주소 확인", "링크 접속"]
}
```

URL의 피싱 mock은 `reasons: ["배송 서비스 사칭", "개인정보 입력 유도"]`와 다음 `details`를 반환합니다.

```json
{
  "domain": "delivery-check.example",
  "blacklisted": null,
  "suspicious_features": ["배송 서비스를 사칭한 도메인", "개인정보 입력 유도"]
}
```

정상 문자 결과는 `reasons: []`, `details: {"urls": [], "suspicious_texts": []}`입니다.
정상 URL 결과는 `reasons: []`, `details: {"domain": "example.com", "blacklisted": null, "suspicious_features": []}`입니다.
각 유형의 `recommendation`에는 링크 접속·개인정보 입력 전 확인 등의 권고 문구가 포함됩니다.

결과는 요청 내용과 관계없는 고정 예시입니다. mock 입력·파일·결과는 저장하지 않으며
`/api/history`에도 추가되지 않습니다. 등록된 세 UUID 외의 결과 조회는 기존 DB 조회를 유지합니다.

## 5. 분석 상태·결과 조회

`GET /api/result/{id}`

요청 본문은 없으며, 경로의 `id`에 접수 응답으로 받은 UUID를 넣습니다.

```bash
curl http://localhost:8000/api/result/550e8400-e29b-41d4-a716-446655440000
```

응답: **200 OK**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "type": "sms",
  "status": "pending",
  "risk_level": null,
  "score": null,
  "summary": null,
  "reasons": [],
  "recommendation": null,
  "details": {},
  "error": null,
  "created_at": "2026-11-29T01:00:00Z",
  "updated_at": "2026-11-29T01:00:00Z"
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| id | string (UUID) | 분석 요청 ID |
| type | string | `voice`, `sms`, `url` |
| status | string | `pending`, `processing`, `completed`, `failed` |
| risk_level | string 또는 null | `low`, `medium`, `high`, `unknown` |
| score | number 또는 null | 분석 점수 |
| summary | string 또는 null | 분석 요약 |
| reasons | string[] | 판단 근거 |
| recommendation | string 또는 null | 권고 문구 |
| details | object | 유형별 상세 결과 |
| error | string 또는 null | 분석 오류 원인 |
| created_at | string (ISO 8601) | 요청 생성 시각, UTC |
| updated_at | string (ISO 8601) | 마지막 갱신 시각, UTC |

With `AI_SERVER_URL` configured, URL/SMS requests transition from `pending` to `processing`, then `completed` or `failed`.
Poll this endpoint until a terminal status is returned. Result fields stay empty until analysis completes.
Without an AI URL, URL/SMS requests remain `pending`. Voice calls the local analyzer and saves its result independently of the AI URL.
원문 문자·URL과 음성 저장 경로는 조회 응답에 포함되지 않습니다.

## 6. 분석 이력 조회

`GET /api/history`

요청 본문은 없으며, 모든 쿼리 파라미터는 선택 사항입니다.

| 파라미터 | 타입 | 허용값 | 기본값 |
|---|---|---|---|
| type | string | `voice`, `sms`, `url` | 전체 유형 |
| status | string | `pending`, `processing`, `completed`, `failed` | 전체 상태 |
| limit | integer | 1~100 | 20 |
| offset | integer | 0 이상 | 0 |

```bash
curl 'http://localhost:8000/api/history?type=sms&status=pending&limit=20&offset=0'
```

응답: **200 OK**. 아래는 해당 조건에 맞는 이력이 없는 경우입니다.

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

- `items`: 결과 조회 API와 동일한 형식의 객체 목록.
- `total`: 필터 적용 후 페이지네이션 전 전체 건수.
- 정렬: 생성 시각 내림차순, 같은 시각이면 UUID 내림차순.
- 현재 사용자 구분 없이 전체 이력을 조회합니다.

## 공통 오류 응답

오류는 다음 JSON 형식으로 반환합니다. `error` 문구는 발생 원인에 따라 달라집니다.

```json
{
  "error": "분석 결과를 찾을 수 없습니다."
}
```

| HTTP 상태 | 발생 조건 |
|---|---|
| 400 Bad Request | 빈 음성 파일 |
| 404 Not Found | 해당 UUID의 결과 없음 |
| 413 Content Too Large | 업로드 크기 초과 |
| 415 Unsupported Media Type | 지원하지 않는 파일 확장자 |
| 422 Unprocessable Entity | 필수값 누락, 잘못된 URL·UUID·쿼리 등 |
| 500 Internal Server Error | 서버 내부 오류 |
