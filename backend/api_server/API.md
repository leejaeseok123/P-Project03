# REST API 호출 가이드

현재 구현 기준으로 요청 방식과 응답 형식을 정리합니다.

- 기본 주소: `http://localhost:8000`
- Swagger UI: <http://localhost:8000/docs>
- 인증 헤더: 필요 없음
- 응답 형식: JSON
- 현재는 AI 서버 연동이 없어 신규 분석 요청은 `pending` 상태로 유지됩니다.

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

`id`는 서버가 생성한 요청별 UUID입니다. 위 값은 예시이며 실제 조회에는 접수 응답에서 받은 값을 사용합니다.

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
현재는 확장자·빈 파일·크기를 검사하고, 오디오 디코딩이나 모델 추론은 수행하지 않습니다.
정상 접수한 음성 파일은 후속 처리를 위해 보관합니다.

응답: **202 Accepted**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440002",
  "status": "pending"
}
```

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

현재 신규 요청은 자동으로 처리되지 않아 `pending`으로 유지되며 분석 결과 필드는 위 예시처럼 비어 있습니다.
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
