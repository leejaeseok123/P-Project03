# URL 피싱 탐지 — 프로젝트 최종 모델

`POST /internal/url`은 기본적으로 `enhanced_rank_deep`을 사용합니다.
URL 형식을 정규화한 뒤 46개 특징(주소 구조·도메인/경로 패턴·고정 Tranco 순위)을 XGBoost에 입력합니다.
모델은 500개 트리, 최대 깊이 7이며 판정 임계값은 `0.7581841945648194`입니다.
HTML 수집·분석, 프론트·백엔드 변경, 원본 학습 데이터는 이번 변경에 포함하지 않습니다.

## 실행 전 최초 1회

기존 AI API 가상환경에서 실행합니다. 학습 당시 모델 형식과 도메인 접미사 처리를 맞추려면 다음 URL 전용 버전을 사용합니다.

```bash
# pip를 쓰는 환경
python -m pip install -r models/url/requirements-final.txt
# uv 가상환경이면 대신: uv pip install -r models/url/requirements-final.txt
python -m models.url.setup_final_model
```

설정 명령은 공식 Tranco 목록 `GVWK`(2019-11-05, 약 23 MB)를 한 번 내려받아 SHA-256을 검증합니다.
이 파일은 Git에서 제외하며 검증된 파일이 이미 있으면 네트워크 요청 없이 재사용합니다.
요청을 분석할 때에는 외부 사이트나 DNS·HTML에 접근하지 않습니다.
Tranco는 인기 순위이며 안전 사이트 보증이나 화이트리스트가 아닙니다.

기존 URL/SMS API를 재시작할 때 사용합니다. 음성 서버의 별도 실행 설정은 유지합니다.

```bash
python -m uvicorn models.app:app --host 127.0.0.1 --port 8003
```

기본 최종 모델에는 별도 환경변수 설정이 필요하지 않습니다. 기존 `URL_MODEL_PATH`가 설정돼 있다면 해당 경로가 우선하므로 해제합니다.

## API 및 복구

요청·최상위 응답 형식은 기존과 같습니다.

```json
{"id":"url-test","url":"https://www.google.com/"}
```

응답의 `details`에는 기존 필드와 함께 `model_version`, `preprocessing_version`, `decision_threshold`가 들어갑니다.
점수는 보정된 피싱 확률이 아니며, 실제 판정은 설정된 임계값을 사용합니다.
구글·네이버·example.com의 루트 주소는 끝의 `/` 유무와 관계없이 같은 점수로 판정합니다.

기존 V2로 복구하려면 `URL_MODEL_PATH`를 해제하고 `URL_MODEL_VERSION=v2`로 API를 재시작합니다.
`URL_MODEL_VERSION=final` 또는 환경변수 미설정이면 최종 모델을 사용합니다.

## 평가 결과와 범위

동일한 공개 PhreshPhish 평가 자료 97,213건 기준입니다.

| 모델 | 피싱 탐지율 | 정상 사이트 오탐률 | F1 |
|---|---:|---:|---:|
| 이전 후보(17개 특징) | 56.23% | 4.27% | 69.00% |
| 최종 선정 모델 | 65.99% | 4.14% | 76.50% |

피싱 37,696건 중 24,876건을 탐지해 이전보다 3,681건을 더 탐지했습니다. 12,820건은 놓쳤습니다.
모델·임계값은 출처별 정상 오탐률을 검증 자료에서 5% 이하로 제한한 뒤 탐지율을 비교해 선택했습니다.
학습 386,171건 / 검증 57,020건 / 평가 113,957건으로 도메인과 사용 가능한 페이지 해시를 분리했습니다.
추가 Phresh 자료의 학습·검증 날짜는 2025-09-08까지, 평가 날짜는 2025-09-09~12-16입니다.

이 공개 평가셋은 이전 실험에서 이미 확인했으므로 독립적인 최종 실서비스 평가를 의미하지 않습니다.
한국어 평가 자료는 정상 7건·피싱 118건뿐이므로 한국어 실사용 성능을 확정하지 않습니다.
별도로 학습·평가 도메인과 겹치지 않는 OpenPhish 양성 피드 86건에서는 56건을 탐지했습니다(이전 47건).
양성 목록만 있는 진단이므로 이 결과에서 정상 오탐률이나 전체 정확도를 추정하지 않습니다.

- [최종 선정 기록 및 자산 체크섬](evaluation/final_selection.json)
- [모든 특징·모델 조합의 평가와 한계](evaluation/enhanced_features.json)
- [별도 양성 피드 진단](evaluation/external_openphish_diagnostic.json)

위 기록은 원본 실험의 동결된 코드·모델 해시를 보관합니다. 이번 브랜치는 최종 실행에 필요한 파일만 추렸습니다.
원본 학습 CSV, HTML 원문, 다른 실험 모델과 학습 스크립트는 포함하지 않습니다.

## 파일 구성

- `model_runtime.py`: 최종 모델 기본 선택, 설정·특징·순위 체크섬 검증, V2 복구
- `url_features_v3.py`, `url_features_v4.py`: 정규화와 최종 URL 특징 추출
- `reputation.py`: 고정 순위 로딩; 순위가 없으면 미확인 값으로 처리
- `setup_final_model.py`: 최초 1회 공식 순위 자료 설치
- `models/final/`: 선정된 모델과 설정
- `models/reputation/snapshot.json`: 순위 자료 출처·날짜·체크섬
- `models/v2/`, `predict_url_v2.py`: 기존 V2 복구용 자산
- `tests/test_url_*.py`: 이번 브랜치의 실행·정규화·모델 전환·API 검사

```bash
python -m unittest discover -s tests -p 'test_url_*.py' -v
```

실제 모델 API 검사는 최초 설정 완료 후 실행됩니다. 초기 설정이 없으면 해당 통합 검사만 사유를 표시하고 건너뜁니다.
API 검사는 기존 공용 앱의 URL 경로를 사용하며 SMS 모델의 성능은 이번 검사 범위가 아닙니다.

출처: [Tranco GVWK](https://tranco-list.eu/list/GVWK),
[PhreshPhish](https://huggingface.co/datasets/phreshphish/phreshphish) (CC-BY-4.0, Dalton et al.).

## 추가 그룹 교차검증 — 2026-12-09

현재 모델과 임계값은 유지한 채, 고정된 46개 특징·XGBoost 500개 트리·깊이 7·seed 42로
개발 자료 443,191건을 5-fold 평가했습니다. 출처/정답 비율을 고려한 그룹 분할이며,
같은 도메인·페이지 해시·정규화 URL 해시로 이어지는 자료는 한 그룹에 둡니다.
각 바깥 학습 fold 안의 20% 그룹을 임계값 검증에 사용하고, 나머지 그룹으로 학습합니다.
출처/정답별 학습 가중치는 학습 부분만으로 계산합니다. 바깥 검증 fold와 기존 테스트
113,957건은 학습·임계값 선택에서 제외했습니다.

| 지표 | 5-fold 평균 | 표본 표준편차(ddof=1) |
|---|---:|---:|
| F1 | 75.57% | 7.41%p |
| 피싱 탐지율 | 63.76% | 9.38%p |
| 정상 오탐률 | 4.08% | 0.89%p |

이는 fold의 산술평균이며, 전체 OOF 예측의 혼동행렬을 합산한 F1 75.90%와 다릅니다.
F1은 62.54~80.61%로 변동했고, 한 fold의 오탐률은 5.57%였습니다. 내부 검증의 5% 제한은
새 fold에서 보장되는 운영 상한이 아닙니다. 단일 모델 seed를 유지했으므로 여러 seed의 변동성
평가는 아니며, 표준편차를 신뢰구간으로 해석하지 않습니다.

별도 실험 후보는 개발 그룹 80%의 344,934건으로 학습하고, 나머지 그룹의 98,257건으로
임계값 0.71801144를 골랐습니다. 기존 테스트의 F1 78.40% / 탐지율 69.02% / 오탐률 4.67%는
위 교차검증 평균과 별도입니다. 현재 모델은 전체 테스트 기준 76.78% / 65.93% / 3.85%이며,
새 후보는 오탐도 늘었습니다. 새 후보·fold 모델은 배포하지 않았고 이 브랜치에도 포함하지 않습니다.

특징과 모델 설정은 과거 실험에서 고른 상태를 고정했습니다. 이번 결과는 전체 모델 선택에 대한
중첩 CV나 처음 보는 자료의 독립 최종 평가가 아닌, 기존 공개 자료에서의 추가 안정성 검사입니다.
고정된 2019년 순위와 적고 불균형한 한국어 자료의 한계도 남아 있습니다.

- [fold별·출처별 결과와 실행 환경/코드 해시](evaluation/group_cv_20261209.json)
- [저장된 예측 재계산 및 분할·체크섬 감사](evaluation/group_cv_20261209_audit.json)
- 누수·임계값 검사 5개 통과. 감사는 OOF 각 행의 1회 평가, 그룹 분리, 혼동행렬·평균·표준편차와 기존 모델 체크섬을 확인했습니다.
- `cross_validate.py`가 `train_normalization.py`와 `train_recent_urls.py`의 고정 공통 함수를 사용합니다.

### 재실행 조건

연구용 가상환경을 별도로 사용합니다. `requirements-cross-validation.txt`는 실험 버전을 고정하므로
운영 URL/SMS 가상환경에 덮어 설치하지 않습니다. 다음 입력은 기존 연구 폴더에서 준비해야 하며,
대용량 캐시·원본 데이터·실험 가중치는 Git에 포함하지 않습니다.

```text
data/url_html/enhanced_feature_cache/features.npz
data/url_html/enhanced_feature_cache/metadata.parquet
data/url_html/enhanced_feature_cache/manifest.json
data/url_html/phreshphish/eval.jsonl  # 기존에 살펴본 도메인 제외용 메타데이터
```

캐시 체크섬과 기존 분할 규모가 다르면 중단합니다. 새 실험에서는 모델 파일을 보존할 수 있도록
아티팩트 폴더와 보고서 경로를 모두 새 이름으로 지정합니다.

```powershell
py -3.12 -m venv .venv-cv
.\.venv-cv\Scripts\python.exe -m pip install -r models/url/requirements-cross-validation.txt
.\.venv-cv\Scripts\python.exe -m unittest discover -s tests -p test_url_cross_validation.py -v
.\.venv-cv\Scripts\python.exe -m models.url.cross_validate --artifacts data/url_html/group_cv_local --output models/url/evaluation/group_cv_local.json --plan-only
.\.venv-cv\Scripts\python.exe -m models.url.cross_validate --artifacts data/url_html/group_cv_local --output models/url/evaluation/group_cv_local.json
```

`.gitattributes`는 실험 소스의 LF와 원본 보고서 바이트를 보존해 감사 체크섬이 checkout 방식에 따라
달라지지 않도록 합니다. 과거 보고서에 기록된 `not_deployed` 등의 상태는 해당 실험 시점의 기록입니다.

## URL 분석 코드 흐름

[서비스](service.py)가 입력 주소를 받아 [모델 실행 코드](model_runtime.py)에 전달합니다. [특징 추출 코드](url_features_v4.py)는 주소 구조와 문자 패턴을 수치화하고, [순위 조회 코드](reputation.py)는 로컬 Tranco 자료에서 순위를 찾습니다. 46개 특징으로 XGBoost 점수를 계산한 뒤 서비스에서 위험 단계와 판단 근거를 응답에 담습니다. 이 과정에서 대상 사이트에 접속하지 않습니다.
