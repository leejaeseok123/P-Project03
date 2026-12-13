## Mock Data api 사용 방법
```bash
python3 backend/api_server/main.py --mock true --reload #보이싱피싱 여부: true
python3 backend/api_server/main.py --mock false --reload #보이싱피싱 여부: false
```

### 서버 상태 체크
``` http request
GET /health

{
    "status": "ok"
}
```

### 음성 파일 업로드 및 검사 요청

```http
POST /api/voice HTTP/1.1
Host: localhost:8000
Content-Type: multipart/form-data; boundary=UploadBoundary

--UploadBoundary
Content-Disposition: form-data; name="file"; filename="record.wav"
Content-Type: audio/wav

<record.wav 파일의 바이너리 데이터>
--UploadBoundary--

리턴: 202 Accepted
{
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "status": "pending"
}
```

### url 업로드 및 검사 요청
``` http request
POST /api/url

{
  "url": "https://example.com"
}

리턴
{
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "status": "pending"
}
```

### sms 업로드 및 검사 요청
``` http request
POST /api/sms

{
  "text": "엄마 나 폰 고장났어. 이 계좌로 송금해줘."
}

리턴
{
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "pending"
}
```

### 결과 확인
위에서 리턴 받은 id를 param으로 주면 됨
```http request
GET /api/result/550e8400-e29b-41d4-a716-446655440002

리턴 200
{
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "type": "voice",
    "status": "completed",
    "risk_level": "high",
    "score": 0.92,
    "summary": "보이스피싱 의심",
    "reasons": [
        "기관 사칭",
        "송금 요구"
    ],
    "recommendation": "송금을 중단하고 해당 기관에 직접 확인하세요.",
    "details": {},
    "error": null,
    "created_at": "2026-12-01T01:00:00Z",
    "updated_at": "2026-12-01T01:00:03Z"
}
```


### HTTP 상태 코드 및 입력 제한
분석 접수 POST (/api/voice, /api/sms, /api/url) - 202
상태·결과·이력 조회 GET  - 200

음성 file | WAV·MP3·M4A 확장자, 빈 파일 불가, 기본 최대 20 MiB

| HTTP 상태 코드 | 발생 조건 |
|---|---|
| `400 Bad Request` | 빈 음성 파일 |
| `404 Not Found` | 해당 ID의 결과 없음 |
| `413 Content Too Large` | 업로드 크기 초과 |
| `415 Unsupported Media Type` | 지원하지 않는 파일 확장자 |
| `422 Unprocessable Entity` | 필수값 누락, 잘못된 URL·UUID·쿼리 등 |
| `500 Internal Server Error` | 서버 내부 오류 |
