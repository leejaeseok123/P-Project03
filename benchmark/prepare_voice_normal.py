import io
import json
import random
import re
import tarfile
import zipfile
from pathlib import Path
import pandas as pd

SEED = 42
random.seed(SEED)


def clean_finance_text(text: str) -> str:
    text = re.sub(r"(?m)^(TX|RX)\s+", "", text)
    text = re.sub(r"[●★○◎□■]+", " ", text)
    text = re.sub(r"\bO{2,}\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_korean_speech_line(line: str) -> str:
    if "::" not in line:
        return ""
    text = line.split("::", 1)[1].strip()
    text = re.sub(r"\(([^()]+)\)/\([^()]+\)", r"\1", text)
    text = re.sub(r"\b[blon]/", "", text)
    text = re.sub(r"[+*()/]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def sample_finance_zip(zip_paths, domain: str, n_samples: int, min_len=300, max_len=3000):
    candidates = []
    for zp in zip_paths:
        with zipfile.ZipFile(zp, "r") as z:
            jsons = [n for n in z.namelist() if n.endswith(".json")]
            picked = random.sample(jsons, min(len(jsons), n_samples * 3))
            for name in picked:
                obj = json.loads(z.read(name).decode("utf-8"))
                raw = obj.get("source", {}).get("consulting_content", "")
                cleaned = clean_finance_text(raw)
                if min_len <= len(cleaned) <= max_len:
                    candidates.append({
                        "id": obj.get("source", {}).get("source_id", name),
                        "domain": domain,
                        "text": cleaned,
                        "label": 0,
                    })
    random.shuffle(candidates)

    seen = set()
    unique_candidates = [c for c in candidates if not (c["id"] in seen or seen.add(c["id"]))]
    return unique_candidates[:n_samples]


def sample_daily_speech(zip_path, tar_keywords, n_samples: int, target_chars=900):
    rows = []
    with zipfile.ZipFile(zip_path, "r") as z:
        tars = [
            n for n in z.namelist()
            if n.endswith(".tar.gz") and any(k in n for k in tar_keywords)
        ]
        for tname in tars:
            raw_bytes = z.read(tname)
            with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as tf:
                for m in tf.getmembers():
                    if m.name.endswith("_scripts.txt"):
                        f = tf.extractfile(m)
                        if not f:
                            continue
                        lines = f.read().decode("utf-8", errors="ignore").splitlines()
                        buf, idx = [], 0
                        for ln in lines:
                            c = clean_korean_speech_line(ln)
                            if not c:
                                continue
                            buf.append(c)
                            joined = " ".join(buf)
                            if len(joined) >= target_chars:
                                rows.append({
                                    "id": f"daily_{Path(tname).stem}_{idx}",
                                    "domain": "daily",
                                    "text": joined,
                                    "label": 0,
                                })
                                buf, idx = [], idx + 1
    random.shuffle(rows)
    return rows[:n_samples]


def main():
    raw_dir = Path("data/voice_normal/raw")
    out_dir = Path("data/voice_normal")
    out_dir.mkdir(parents=True, exist_ok=True)

    train_rows = []
    train_rows += sample_finance_zip([raw_dir / "TL_은행_1.zip", raw_dir / "TL_은행_2.zip"], "bank", 200)
    train_rows += sample_finance_zip([raw_dir / "TL_증권.zip"], "securities", 100)
    train_rows += sample_finance_zip([raw_dir / "TL_보험.zip"], "insurance", 100)
    train_rows += sample_daily_speech(raw_dir / "한국인 대화 음성.zip", ["dialog_01", "dialog_02", "life_01", "life_02"], 100)

    test_rows = []
    test_rows += sample_finance_zip([raw_dir / "VL_은행.zip"], "bank", 100)
    test_rows += sample_finance_zip([raw_dir / "VL_증권.zip"], "securities", 50)
    test_rows += sample_finance_zip([raw_dir / "VL_보험.zip"], "insurance", 50)
    test_rows += sample_daily_speech(raw_dir / "한국인 대화 음성.zip", ["dialog_04", "life_03", "hobby_01"], 100)

    train_df = pd.DataFrame(train_rows).drop_duplicates(subset=["id"])
    test_df = pd.DataFrame(test_rows).drop_duplicates(subset=["id"])

    train_df.to_csv(out_dir / "voice_normal_train.csv", index=False, encoding="utf-8-sig")
    test_df.to_csv(out_dir / "voice_normal_test.csv", index=False, encoding="utf-8-sig")
    print(f"[Done] Saved normal voice datasets -> Train: {len(train_df)} rows, Test: {len(test_df)} rows")


if __name__ == "__main__":
    main()