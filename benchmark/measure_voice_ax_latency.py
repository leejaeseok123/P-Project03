"""Measure real HTTP requests to the submitted A.X worker (no STT)."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import time
import uuid

import httpx
import numpy as np

# Synthetic probe sentences, not an accuracy evaluation dataset.
TEXTS = [
    "안녕하세요 고객센터입니다.",
    "오늘 배송 예정인 상품을 문 앞에 두겠습니다.",
    "예약하신 진료 시간은 내일 오후 두 시입니다.",
    "지금 계좌가 범죄에 이용되어 안전 계좌로 돈을 옮겨야 합니다.",
    "저는 검찰 수사관이며 본인 명의 계좌를 확인하려고 연락드렸습니다.",
    "인증번호를 알려주시면 대출 신청을 대신 진행하겠습니다.",
    "공식 고객센터 번호로 다시 전화하여 확인해 주세요.",
    "휴대폰이 고장 나서 다른 번호로 연락했으니 상품권을 사서 보내 주세요.",
    "개인정보나 비밀번호는 상담원에게도 알려주시면 안 됩니다.",
    "원격 제어 앱을 설치하고 화면에 보이는 승인 버튼을 눌러 주세요.",
    "이번 달 이용 요금은 등록하신 계좌에서 자동으로 출금됩니다.",
    "수사 내용은 가족에게도 말하면 안 되니 혼자 은행으로 가세요.",
    "점심 먹고 회의 자료를 같이 검토하면 좋겠습니다.",
    "기존 대출을 먼저 상환하면 더 낮은 금리로 바로 대출해 드립니다.",
    "분실하신 카드는 사용 정지되었으며 재발급 안내를 보내드리겠습니다.",
    "환급금을 받으려면 문자 링크에서 계좌 비밀번호를 입력해 주세요.",
    "주문하신 물건의 반품 접수가 정상적으로 완료되었습니다.",
    "지금 송금하지 않으면 체포 영장이 집행될 수 있습니다.",
    "내일 약속 장소는 지하철역 출구 앞입니다.",
    "금융감독원 직원이 방문할 테니 현금을 인출해서 전달해 주세요.",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:18005")
    parser.add_argument("--device", required=True, help="Worker device used for this run")
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    records = []
    with httpx.Client(base_url=args.url, timeout=60, trust_env=False) as client:
        client.get("/health").raise_for_status()

        def request(text):
            session = "latency-" + uuid.uuid4().hex
            try:
                began = time.perf_counter()
                response = client.post("/internal/voice/risk", json={
                    "session_id": session, "utterance_id": 1, "text": text,
                })
                elapsed = time.perf_counter() - began
                response.raise_for_status()
                data = response.json()
                if data["model_version"] != "voice-learned-early-dual-v1":
                    raise ValueError("Unexpected model version")
                return {"text": text, "request_seconds": elapsed,
                        "inference_seconds": data["inference_ms"] / 1000,
                        "model_version": data["model_version"]}
            finally:
                client.delete("/internal/voice/risk/" + session).raise_for_status()

        for text in TEXTS[:5]:
            request(text)
        for iteration in range(args.rounds):
            for text in TEXTS:
                records.append({"round": iteration + 1, **request(text)})
            print(f"Measured {len(records)} requests", flush=True)

    values = [r["request_seconds"] for r in records]
    result = {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": args.url + "/internal/voice/risk",
        "hardware": subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        "platform": platform.platform(), "device": args.device,
        "versions": {p: importlib.metadata.version(p) for p in ("torch", "transformers", "scikit-learn", "httpx")},
        "conditions": "Sequential loopback HTTP; persistent client; 5 warmup requests excluded; fresh session per request; 20 synthetic single sentences x rounds; worker clears encoder cache after each request; excludes STT/model loading/session deletion; not the LLM evaluation input set or hardware-matched comparison",
        "n": len(records), "warmup_n": 5,
        "p50_seconds": float(np.percentile(values, 50)),
        "p95_seconds": float(np.percentile(values, 95)),
        "records": records,
    }
    output = Path(__file__).resolve().parent / "results" / "voice_ax_latency.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("n", "p50_seconds", "p95_seconds", "hardware", "device")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
