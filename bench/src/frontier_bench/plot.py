"""Generate results/benchmark.png comparing stock vs tuned MedGemma 2 E4B (and Whisper)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from frontier_bench.schema import BenchmarkResult, load_results_dir

TASK_DISPLAY = {
    "afrimedqa_v2_mcq": ("AfriMed-QA v2\n(MCQ Acc, higher better)", True),
    "iyawobench_v1_triage": ("IyawoBench v1\n(Triage Acc, higher better)", True),
    "who_idsr_followups": ("WHO IDSR Follow-ups\n(F1, higher better)", True),
    "afrispeech_dialog_medical": ("AfriSpeech-Dialog\n(1 - WER, higher better)", False),
}

MODEL_COLORS = {
    "medgemma-2-e4b-stock": "#4C78A8",
    "medgemma-2-e4b-tuned": "#2CA02C",
    "whisper-large-v3": "#F58518",
}


def render_benchmark_chart(
    results: list[BenchmarkResult],
    output_path: str | Path,
    title: str = "Frontier Sentinel: Stock vs Fine-Tuned MedGemma 2 E4B (Held-Out Test)",
) -> Path:
    """Render grouped bar chart of benchmark results to output_path (PNG)."""
    if not results:
        raise ValueError("No benchmark results provided to plot")

    by_task_model: dict[str, dict[str, BenchmarkResult]] = {}
    for res in results:
        by_task_model.setdefault(res.task, {})[res.model_id] = res

    tasks = [t for t in TASK_DISPLAY if t in by_task_model]
    for t in sorted(by_task_model):
        if t not in tasks:
            tasks.append(t)

    models_ordered: list[str] = []
    for preferred in ("whisper-large-v3", "medgemma-2-e4b-stock", "medgemma-2-e4b-tuned"):
        if any(preferred in by_task_model[t] for t in tasks):
            models_ordered.append(preferred)
    for t in tasks:
        for m in sorted(by_task_model[t]):
            if m not in models_ordered:
                models_ordered.append(m)

    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=160)
    x = np.arange(len(tasks))
    n_models = max(1, len(models_ordered))
    width = 0.72 / n_models

    for idx, model_id in enumerate(models_ordered):
        vals = []
        annotations = []
        for task in tasks:
            res = by_task_model[task].get(model_id)
            if res is None:
                vals.append(0.0)
                annotations.append("")
                continue
            if res.metric.lower() == "wer":
                score = max(0.0, 1.0 - res.value) * 100.0
                ann = f"WER {res.value * 100:.1f}%"
            else:
                score = res.value * 100.0
                ann = f"{score:.1f}%"
            vals.append(score)
            annotations.append(ann)

        offset = (idx - (n_models - 1) / 2.0) * width
        color = MODEL_COLORS.get(model_id, "#7F7F7F")
        bars = ax.bar(x + offset, vals, width=width * 0.92, label=model_id, color=color)
        for bar, ann in zip(bars, annotations):
            if ann:
                ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    bar.get_height() + 1.4,
                    ann,
                    ha="center",
                    va="bottom",
                    fontsize=8.5,
                    fontweight="bold",
                )

    labels = [TASK_DISPLAY.get(t, (t, True))[0] for t in tasks]
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5)
    ax.set_ylabel("Score (%) [Higher is better]", fontsize=10)
    ax.set_ylim(0, 112)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.set_axisbelow(True)
    ax.set_title(title, fontsize=11.5, fontweight="bold", pad=12)
    ax.legend(frameon=False, loc="upper right")
    plt.tight_layout()

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160)
    plt.close(fig)
    return out


def plot_from_results_dir(results_dir: str | Path, output_path: str | Path | None = None) -> Path:
    root = Path(results_dir)
    results = load_results_dir(root)
    target = Path(output_path) if output_path is not None else root / "benchmark.png"
    return render_benchmark_chart(results, target)
