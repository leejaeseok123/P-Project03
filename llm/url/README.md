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

## 5. Usage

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
| `models/v2/V2_A_All.json` | Trained XGBoost model |
| `models/v2/V2_A_All_config.json` | Feature list and classification threshold |

## 7. Limitations
- Uses only lexical and structural URL features
- No live website inspection or blacklist lookup
- False positive rates vary across datasets
- A low phishing score does not guarantee that a URL is safe
