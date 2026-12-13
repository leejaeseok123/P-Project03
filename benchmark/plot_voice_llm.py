"""Plot documented LLM fusion accuracy and uncached request latency.

Run from the repository root: python benchmark/plot_voice_llm.py
Requires matplotlib. Sources: models/voice/README.md (fusion table and latency).
"""

from pathlib import Path
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter


def main():
    root = Path(__file__).resolve().parents[1]
    ax_timing = json.loads((root / "benchmark/results/voice_ax_latency.json").read_text())
    available = {font.name for font in font_manager.fontManager.ttflist}
    for name in ("AppleGothic", "NanumGothic", "Malgun Gothic", "Noto Sans CJK KR"):
        if name in available:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams.update({"font.size": 13, "axes.unicode_minus": False})

    # Test set: 153 phishing + 202 normal calls. TP counts correspond to the
    # documented recalls (98.04%, 98.04%, 96.73%, 96.73%).
    tp = [150, 150, 148, 148]
    fp = [19, 17, 27, 42]
    correct = [positive + 202 - false for positive, false in zip(tp, fp)]
    accuracy = [count / 355 * 100 for count in correct]
    labels = ["A.X 단독 (현재 사용)", "A.X + LLM 10%", "A.X + LLM 25%", "A.X + LLM 50%"]
    colors = ["#ff7f0e", "#1f77b4", "#1f77b4", "#1f77b4"]

    fig, (left, right) = plt.subplots(1, 2, figsize=(16.5, 7.6), gridspec_kw={"width_ratios": [1.45, 1]})
    fig.subplots_adjust(left=0.17, right=0.96, top=0.77, bottom=0.21, wspace=0.32)
    fig.suptitle("LLM 결합 시 정확도와 요청 소요 시간", fontsize=23, y=0.96)
    fig.text(0.5, 0.875, "A.X + Qwen3.5-4B 가중합 실험", ha="center", fontsize=15, color="#555555")

    left.barh(labels, accuracy, color=colors, height=0.62)
    left.invert_yaxis()
    left.set_xlim(0, 110)
    left.set_xticks([0, 20, 40, 60, 80, 100])
    left.xaxis.set_major_formatter(PercentFormatter())
    left.set_title("분류 정확도 · 높을수록 좋음", pad=20)
    left.set_xlabel("정확도 = (TP + TN) / 전체 통화", labelpad=12)
    for i, value in enumerate(accuracy):
        left.text(value + 1.2, i, f"{value:.2f}%", va="center", fontsize=14)

    times = [3.88, 6.07]
    ax_times = [ax_timing["p50_seconds"], ax_timing["p95_seconds"]]
    right.barh([-0.18, 0.82], ax_times, color="#ff7f0e", height=0.30, label="A.X (이번 측정)")
    right.barh([0.18, 1.18], times, color="#1f77b4", height=0.30, label="LLM (기존 기록)")
    right.set_yticks([0, 1], ["중앙값 (P50)", "95백분위 (P95)"])
    right.invert_yaxis()
    right.set_xlim(0, 7.3)
    right.set_title("요청 시간 · 낮을수록 좋음", pad=20)
    right.set_xlabel("소요 시간 (초 / 요청)", labelpad=12)
    for i, value in enumerate(times):
        right.text(value + 0.12, i + 0.18, f"{value:.2f}초", va="center", fontsize=14)
    for i, value in enumerate(ax_times):
        right.text(value + 0.12, i - 0.18, f"{value * 1000:.2f}ms", va="center", fontsize=14, color="#bd5700")
    right.legend(loc="upper center", bbox_to_anchor=(0.5, -0.19), frameon=False, ncol=2, fontsize=11)

    for ax in (left, right):
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=0.2)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=10)

    output = Path(__file__).resolve().parents[1] / "docs" / "figures" / "voice_llm_accuracy_latency.png"
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)
    print(output)


if __name__ == "__main__":
    main()
