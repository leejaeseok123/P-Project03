# 피싱주의보 모바일 앱

React Native(Expo) 기반 피싱 탐지 앱이다. 통화 내용을 실시간으로 듣고 위험도를 보여 주며, 문자·URL·통화 녹음 파일을 붙여 넣거나 올려서 분석할 수 있다.

## 화면 구성

| 화면 | 파일 | 설명 |
| --- | --- | --- |
| 홈 | `src/app/index.tsx` | 실시간 통화 분석을 맨 위에 두고, 문자·URL·녹음 분석으로 이동 |
| 실시간 통화 | `src/app/live.tsx` | 마이크 녹음 → 실시간 전사 표시, 위험도 3단계(안전·주의·위험) 표시 |
| 문자 분석 | `src/app/sms.tsx` | 받은 문자를 붙여 넣어 스미싱 여부 분석 |
| URL 검사 | `src/app/url.tsx` | 링크를 붙여 넣어 피싱 여부 분석 (사이트에 접속하지 않음) |
| 통화 녹음 분석 | `src/app/voice.tsx` | 녹음 파일을 선택해 분석 |
| 분석 결과 | `src/app/result/[id].tsx` | 위험도, 판단 근거, 대처 방법, 위험 시 112 신고 연결 |

## 폴더 구조

```text
frontend/mobile/
├── src/
│   ├── app/          # 화면 (expo-router 파일 기반 라우팅)
│   ├── api/
│   │   ├── client.ts      # 문자·URL·녹음 분석 요청, 결과 조회
│   │   └── voiceChunk.ts  # 실시간 통화 음성 청크 전송
│   ├── components/   # 공통 UI (Glass, MicButton, ResultCard 등)
│   └── theme.ts      # 색상·폰트
├── assets/images/    # 글래스 효과·마이크 이미지
└── .env.example      # 환경 변수 예시
```

## 실시간 통화 전송 방식

모바일 OS 보안 정책상 앱이 통화 음성을 직접 가져올 수 없어서, 스피커폰 상태에서 마이크 입력을 사용한다.

1. `expo-audio`로 16kHz·모노 녹음을 유지하면서 **1초마다 WAV 파일**로 잘라 보낸다.
2. `POST /api/voice/chunk`로 `session_id`, `chunk_index`, `is_last`, `file`을 전송한다 (multipart).
3. 응답의 전사 문장과 위험 점수를 화면에 누적해 보여 준다.

## 실행 방법

```bash
cd frontend/mobile
cp .env.example .env   # 백엔드 주소 입력
npm ci
npx expo start
```

`.env` 설정

```dotenv
EXPO_PUBLIC_API_URL=http://127.0.0.1:8000
EXPO_PUBLIC_USE_MOCK=false
```

- 실제 기기: 백엔드 PC의 LAN IP 사용 (같은 와이파이)
- Android 에뮬레이터: `http://10.0.2.2:8000`
- 백엔드 없이 화면만 확인: `EXPO_PUBLIC_USE_MOCK=true`
- 같은 와이파이가 아닐 때: `npx expo start --tunnel`

## 주요 라이브러리

- Expo SDK 58, expo-router
- expo-audio (실시간 녹음), expo-document-picker (녹음 파일 선택)
- @shopify/react-native-skia, react-native-reanimated (글래스 효과·애니메이션)
