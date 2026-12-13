# URL 피싱 탐지 및 AI 서버 연동

이 문서는 URL 피싱 탐지 모델, GPU AI 서버와 백엔드의 연결, 실시간 음성 전사 전달에서 구현한 부분을 설명한다.

## URL 피싱 탐지

Kaggle, PhiUSIIL, PhreshPhish의 정상·피싱 라벨을 활용해 XGBoost 이진 분류 모델을 학습했다. URL 구조·문자 패턴과 미리 저장한 Tranco 순위를 포함한 46개 특징을 입력으로 사용한다. 분석 중 대상 사이트에는 접속하지 않는다.

- [URL 특징 추출](../../models/url/url_features_v4.py)에서 주소의 수치 특징을 만든다.
- [모델 실행 코드](../../models/url/model_runtime.py)에서 모델과 설정을 읽고 점수를 계산한다.
- [URL 서비스](../../models/url/service.py)에서 분석 결과를 API 응답에 맞게 구성한다.
- 데이터 분할, 임계값, 테스트 및 그룹 교차검증 결과는 [URL 모델 문서](../../models/url/README.md)에 정리되어 있다.

## GPU AI 서버 연동

로컬 백엔드는 [AI 호출 코드](../../backend/api_server/ai_client.py)를 통해 [FastAPI AI 서버](../../models/app.py)에 분석을 요청한다. 원격 GPU 환경에서는 SSH 포트 포워딩을 통해 로컬 8001 포트를 음성 전사 서버에, 8003 포트를 분석 API에 연결한다. 음성 위험도 요청은 GPU 호스트의 [내부 프록시](../../models/voice/risk_proxy.py)를 거쳐 8005 판별 서버로 전달된다.

## 실시간 음성 전사 전달 및 지연 개선

[음성 중계 코드](../../backend/api_server/api/voice_chunk.py)는 앱에서 받은 음성 조각을 WebSocket으로 전사 서버에 전달한다. WebSocket 자동 프록시 탐색을 끄고, 확정된 전사문은 위험도 분석이 끝나기 전에 앱에 전달하도록 구성했다. 결과를 기다리는 동안에도 다음 음성 조각의 전송을 이어갈 수 있다.
