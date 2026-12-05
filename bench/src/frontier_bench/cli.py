"""CLI for preparing benchmark splits, auditing datasets, and generating charts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from frontier_bench.followups import load_followup_scenarios
from frontier_bench.plot import plot_from_results_dir
from frontier_bench.speech_afrispeech import (
    build_afrispeech_medical_splits,
    load_afrispeech_dialog_metadata,
)
from frontier_bench.text_afrimedqa import (
    build_clean_afrimedqa_splits,
    load_afrimedqa_raw,
)
from frontier_bench.text_iyawobench import load_iyawobench


def cmd_prepare(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. AfriMed-QA v2
    raw_rows, src = load_afrimedqa_raw(cache_dir=out_dir / "cache/afrimedqa")
    afrimed_splits = build_clean_afrimedqa_splits(raw_rows, source=src)
    afrimed_splits.save_jsonl(out_dir / "splits")

    # 2. IyawoBench v1.0 (held-out test only)
    _vignettes, iyawo_meta = load_iyawobench(cache_dir=out_dir / "cache/iyawobench")
    (out_dir / "splits" / "iyawobench_audit.json").write_text(
        json.dumps(iyawo_meta, indent=2) + "\n", encoding="utf-8"
    )

    # 3. WHO IDSR / CEBS Follow-ups
    fu_train = load_followup_scenarios(split="train")
    fu_test = load_followup_scenarios(split="test")
    fu_audit = {
        "train_scenarios": len(fu_train),
        "test_scenarios": len(fu_test),
        "test_negative_controls": sum(1 for s in fu_test if not s.expected_categories),
    }
    (out_dir / "splits" / "followups_audit.json").write_text(
        json.dumps(fu_audit, indent=2) + "\n", encoding="utf-8"
    )

    # 4. AfriSpeech-Dialog medical
    speech_rows = load_afrispeech_dialog_metadata(cache_dir=out_dir / "cache/afrispeech_dialog")
    speech_splits = build_afrispeech_medical_splits(speech_rows)
    speech_splits.save_jsonl(out_dir / "splits")

    summary = {
        "afrimedqa_v2": afrimed_splits.audit,
        "iyawobench_v1": iyawo_meta,
        "who_idsr_followups": fu_audit,
        "afrispeech_dialog_medical": speech_splits.audit,
    }
    print(json.dumps(summary, indent=2))


def cmd_plot(args: argparse.Namespace) -> None:
    out = plot_from_results_dir(args.results_dir, args.output)
    print(f"Wrote chart to {out}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="frontier-bench")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Download public datasets and build clean train/test splits")
    p_prep.add_argument("--out-dir", default=".cache/prepared", help="Directory for cache and JSONL splits")
    p_prep.set_defaults(func=cmd_prepare)

    p_plot = sub.add_parser("plot", help="Render results/benchmark.png from Contract 3 JSON files")
    p_plot.add_argument("--results-dir", default="../results", help="Directory containing results/*.json")
    p_plot.add_argument("--output", default=None, help="Output PNG path (default: <results-dir>/benchmark.png)")
    p_plot.set_defaults(func=cmd_plot)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
