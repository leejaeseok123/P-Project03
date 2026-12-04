# URL Phishing Detection

## 1. Overview
- URL phishing detection using XGBoost
- Binary classification based on 17 URL-based features
- Outputs a phishing score and classification result for a given URL

## 2. Dataset
- **PhiUSIIL Phishing URL Dataset** (UCI)
- **Malicious URLs Dataset** (Kaggle)
  - Used benign and phishing samples only
- Removed duplicate and invalid URLs
- Sampled data by source and class
- **Total: 119,994 samples**

| Split | Samples |
|---|---:|
| Train | 86,307 |
| Validation | 16,896 |
| Test | 16,791 |

## 3. Model
- **Model:** XGBoost Classifier (V2-A)
- **Input:** URL string
- **Output:** Phishing score and classification result
- **Features:** 17 lexical and structural features
  - URL length, domain length, digit count, special characters, subdomains, HTTPS, etc.
- **Labels:** Benign (0), Phishing (1)
- **Threshold:** 0.40
  - Selected based on the validation F1-score

## 4. Evaluation Results

**V2-A — Test Set (16,791 samples)**

| Metric | Result |
|---|---:|
| Precision | 93.96% |
| Recall | 95.87% |
| F1-score | **94.90%** |
| ROC-AUC | 0.9894 |
| FPR | 5.29% |

**Performance by Dataset**

| Dataset | Recall | FPR |
|---|---:|---:|
| PhiUSIIL | 98.83% | 0.15% |
| Kaggle | 93.18% | 10.43% |

- Observed poor external performance with the initial single-dataset model
- Trained V2-A using samples from both datasets
- Performance still varies by data source
- Further evaluation on an independent external dataset is needed

## 5. Local Model Usage

**Install dependencies**

```bash
pip install xgboost pandas tldextract
```

**Run from the project root**

```bash
python -m llm.url.predict_url_v2
```

**Python example**

```python
from llm.url.predict_url_v2 import predict_url

result = predict_url("https://www.google.com")
print(result)
```

**Output fields**
- `url`: Input URL
- `phishing_score`: XGBoost phishing class score
- `threshold`: Classification threshold
- `is_suspicious`: Phishing detection result (True/False)
- `risk_level`: LOW / SUSPICIOUS

## 6. File Structure

| File | Description |
|---|---|
| `url_features_v2.py` | URL feature extraction |
| `predict_url_v2.py` | Model loading and inference |
| `service.py` | API response formatting, risk levels, and rule-based explanations |
| `models/v2/V2_A_All.json` | Trained XGBoost model |
| `models/v2/V2_A_All_config.json` | Feature list and classification threshold |

## 7. Limitations
- Uses only lexical and structural URL features
- No live website inspection or blacklist lookup
- False positive rates vary across datasets
- A low phishing score does not guarantee that a URL is safe

## 8. API Usage

The shared FastAPI server exposes URL analysis at `POST /internal/url`.
`llm/app.py` receives the request, `llm/schemas.py` validates it, and `llm/url/service.py` calls the existing model and formats the response.

**Start the server**

Run from the project root using Python 3.12 or 3.13:

```bash
uv sync
uv run uvicorn llm.app:app --host 127.0.0.1 --port 8001
```

This starts the shared URL and SMS server. Install the full project dependencies for API use; the minimal packages in Section 5 cover only local URL inference.

**Health check**

```bash
curl http://127.0.0.1:8001/health
```

Returns `{"status":"ok"}` when the server responds.

**Analyze a URL**

```bash
curl -X POST http://127.0.0.1:8001/internal/url \
  -H "Content-Type: application/json" \
  -d '{"id":"url-001","url":"https://example.com"}'
```

`id` must be a non-empty string. `url` must be a string between 1 and 8,192 characters.

**Response fields**

The API uses the common response schema shared with SMS analysis. It differs from the direct Python output in Section 5.

| Field | Description |
|---|---|
| `id` | Request ID returned unchanged |
| `risk_level` | `low`, `medium`, or `high` |
| `score` | XGBoost phishing prediction score (0–1) |
| `summary` | Korean summary based on the risk level |
| `reasons` | Rule-based explanations in Korean; empty for `low` risk |
| `details.domain` | Hostname extracted from the URL |
| `details.blacklisted` | Always `null`; no blacklist lookup is performed |
| `details.suspicious_features` | URL characteristics matched by the explanation rules |

Risk levels use the threshold in `models/v2/V2_A_All_config.json` (approximately 0.40):

- `high`: score >= `max(0.8, threshold)`
- `medium`: score >= `threshold` and below the `high` cutoff
- `low`: score < `threshold`

Explanations use rules such as an IP-address host, missing HTTPS, excessive subdomains, or a long URL. They are separate from the model's score.

**Errors**

- HTTP 422: missing fields, invalid field types, or length limit violations
- HTTP 400: a `ValueError` raised by URL analysis, including whitespace-only input; response format is `{"error":"..."}`

Interactive API documentation is available at `http://127.0.0.1:8001/docs`.

**Integration tests**

The shared API test suite includes a real-model URL request and a health check:

```bash
uv run python -m unittest discover -s tests -p "test_sms_api.py" -v
```
