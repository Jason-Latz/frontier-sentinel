#!/usr/bin/env python3
"""Build self-contained 16:9 HTML pitch deck at pitch/deck/index.html.

Reads Contract 3 benchmark JSON files from ../../results/*.json if present at build
time and inlines them into the benchmark slide. When no real results exist, renders
clearly labelled PLACEHOLDER bars. No network requests at runtime.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "results"
OUT_HTML = Path(__file__).resolve().parent / "index.html"


def load_benchmark_results(results_dir: Path) -> list[dict[str, Any]]:
    """Load Contract 3 JSON files from results/*.json if available."""
    if not results_dir.exists():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(results_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and {"model_id", "task", "metric", "value"}.issubset(data.keys()):
            records.append(data)
    return records


def build_benchmark_slide_body(records: list[dict[str, Any]]) -> tuple[str, str]:
    """Return (inner_html, caption) for Slide 7 (Benchmark)."""
    if not records:
        # Clearly labelled placeholder bars matching Workstream 1's 4 held-out tasks
        rows = [
            {
                "task": "AfriSpeech-Dialog (WER, lower is better)",
                "metric_note": "6 held-out conversations, 61 segments",
                "stock_label": "Stock E4B",
                "stock_val": 28.0,
                "tuned_label": "Tuned E4B",
                "tuned_val": 16.0,
                "unit": "%",
                "max_val": 40.0,
            },
            {
                "task": "AfriMed-QA v2 (Accuracy, higher is better)",
                "metric_note": "722 deduped expert MCQs",
                "stock_label": "Stock E4B",
                "stock_val": 68.3,
                "tuned_label": "Tuned E4B",
                "tuned_val": 76.0,
                "unit": "%",
                "max_val": 100.0,
            },
            {
                "task": "IyawoBench v1.0 (Triage accuracy, Nigeria)",
                "metric_note": "200 held-out febrile vignettes",
                "stock_label": "Stock E4B",
                "stock_val": 54.0,
                "tuned_label": "Tuned E4B",
                "tuned_val": 72.0,
                "unit": "%",
                "max_val": 100.0,
            },
            {
                "task": "WHO IDSR Follow-Ups (Macro F1)",
                "metric_note": "25 scenarios incl. 6 negative controls",
                "stock_label": "Stock E4B",
                "stock_val": 48.0,
                "tuned_label": "Tuned E4B",
                "tuned_val": 82.0,
                "unit": "%",
                "max_val": 100.0,
            },
        ]
        bars_html = []
        for r in rows:
            s_pct = min(100.0, max(4.0, (r["stock_val"] / r["max_val"]) * 100.0))
            t_pct = min(100.0, max(4.0, (r["tuned_val"] / r["max_val"]) * 100.0))
            bars_html.append(
                f"""
                <div class="bench-row">
                  <div class="bench-meta">
                    <div class="bench-task">{html.escape(r["task"])}</div>
                    <div class="bench-sub">{html.escape(r["metric_note"])}</div>
                  </div>
                  <div class="bench-bars">
                    <div class="bar-line">
                      <span class="bar-tag muted">STOCK</span>
                      <div class="bar-track"><div class="bar-fill neutral placeholder-stripe" style="width:{s_pct:.1f}%"></div></div>
                      <span class="bar-num muted">~{r["stock_val"]:.1f}{r["unit"]}</span>
                    </div>
                    <div class="bar-line">
                      <span class="bar-tag accent">TUNED</span>
                      <div class="bar-track"><div class="bar-fill alarm placeholder-stripe" style="width:{t_pct:.1f}%"></div></div>
                      <span class="bar-num accent">~{r["tuned_val"]:.1f}{r["unit"]}</span>
                    </div>
                  </div>
                </div>
                """
            )
        body = f"""
        <div class="placeholder-banner">PLACEHOLDER BARS - AWAITING MODAL RUNS IN results/*.json</div>
        <div class="bench-grid">
          {''.join(bars_html)}
        </div>
        """
        caption = "Placeholder bars only; rebuild with pitch/deck/build.py once results/*.json lands."
        return body, caption

    # Group real Contract 3 records by task
    by_task: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        by_task.setdefault(str(rec["task"]), []).append(rec)

    rows_html = []
    for task_name, items in list(by_task.items())[:4]:
        metric = str(items[0].get("metric", "score"))
        n_items = items[0].get("n_items", 0)
        is_pct = all(0.0 <= float(x["value"]) <= 1.0 for x in items)
        max_val = 1.0 if is_pct else max(float(x["value"]) for x in items) * 1.15 or 1.0
        bar_lines = []
        for item in items[:3]:
            val = float(item["value"])
            pct = min(100.0, max(4.0, (val / max_val) * 100.0))
            model_id = str(item["model_id"])
            is_tuned = "tuned" in model_id.lower() or "lora" in model_id.lower()
            cls_tag = "accent" if is_tuned else "muted"
            cls_bar = "alarm" if is_tuned else "neutral"
            val_str = f"{val * 100:.1f}%" if is_pct else f"{val:.2f}"
            bar_lines.append(
                f"""
                <div class="bar-line">
                  <span class="bar-tag {cls_tag}">{html.escape(model_id)}</span>
                  <div class="bar-track"><div class="bar-fill {cls_bar}" style="width:{pct:.1f}%"></div></div>
                  <span class="bar-num {cls_tag}">{val_str}</span>
                </div>
                """
            )
        rows_html.append(
            f"""
            <div class="bench-row">
              <div class="bench-meta">
                <div class="bench-task">{html.escape(task_name)} ({html.escape(metric)})</div>
                <div class="bench-sub">Held-out test split (n = {n_items})</div>
              </div>
              <div class="bench-bars">
                {''.join(bar_lines)}
              </div>
            </div>
            """
        )

    body = f"""
    <div class="bench-grid">
      {''.join(rows_html)}
    </div>
    """
    caption = "MedGemma 2 E4B held-out African clinical and speech evaluation (zero train/test overlap)."
    return body, caption


def render_deck(poll_url: str, results_dir: Path) -> str:
    records = load_benchmark_results(results_dir)
    bench_body, bench_caption = build_benchmark_slide_body(records)
    safe_poll_url = html.escape(poll_url, quote=True)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Frontier Sentinel - Pitch Deck</title>
<style>
  :root {{
    --bg: #090B0E;
    --surface: #11151B;
    --border: #202733;
    --ink: #F2F4F8;
    --muted: #8B95A5;
    --dim: #556070;
    --bar-neutral: #3A4556;
    --alarm: #E5484D;
    --alarm-soft: rgba(229, 72, 77, 0.14);
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: "SF Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}

  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}

  html, body {{
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #000000;
    color: var(--ink);
    font-family: var(--font-sans);
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}

  #viewport {{
    width: 100vw;
    height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }}

  #deck {{
    position: relative;
    width: 1920px;
    height: 1080px;
    background: var(--bg);
    overflow: hidden;
    transform-origin: center center;
  }}

  .slide {{
    position: absolute;
    inset: 0;
    width: 1920px;
    height: 1080px;
    padding: 88px 112px 92px 112px;
    display: none;
    flex-direction: column;
    justify-content: space-between;
    overflow: hidden;
    background: var(--bg);
  }}

  .slide.active {{
    display: flex;
  }}

  /* Consistent header & caption system */
  .eyebrow {{
    font-size: 20px;
    font-weight: 600;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: var(--muted);
  }}

  .eyebrow .accent-dot {{
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--alarm);
    margin-right: 14px;
    vertical-align: middle;
  }}

  .slide-body {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-height: 0;
  }}

  .caption {{
    font-size: 22px;
    font-weight: 400;
    color: var(--muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    padding-top: 24px;
    border-top: 1px solid var(--border);
  }}

  .counter {{
    position: absolute;
    right: 112px;
    bottom: 34px;
    font-family: var(--font-mono);
    font-size: 18px;
    color: var(--dim);
    letter-spacing: 0.08em;
    pointer-events: none;
  }}

  /* Shared type scale */
  .hero-num {{
    font-family: var(--font-mono);
    font-size: 148px;
    font-weight: 700;
    line-height: 1.0;
    letter-spacing: -0.04em;
    font-variant-numeric: tabular-nums;
  }}

  .big-num {{
    font-family: var(--font-mono);
    font-size: 88px;
    font-weight: 700;
    line-height: 1.05;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
  }}

  .mid-num {{
    font-family: var(--font-mono);
    font-size: 52px;
    font-weight: 700;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
  }}

  .display-title {{
    font-size: 84px;
    font-weight: 700;
    line-height: 1.08;
    letter-spacing: -0.03em;
    color: var(--ink);
  }}

  .accent {{ color: var(--alarm); }}
  .muted {{ color: var(--muted); }}
  .dim {{ color: var(--dim); }}

  /* Slide 1: Poll */
  .poll-frame-wrap {{
    width: 100%;
    height: 700px;
    border: 1px solid var(--border);
    border-radius: 16px;
    background: var(--surface);
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}

  .poll-iframe {{
    width: 100%;
    height: 100%;
    border: 0;
    background: var(--surface);
    display: none;
  }}

  .poll-fallback {{
    width: 100%;
    height: 100%;
    padding: 56px 64px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}

  .poll-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 36px;
    margin-top: 32px;
  }}

  .poll-card {{
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 36px 32px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 360px;
  }}

  .poll-q {{
    font-size: 26px;
    line-height: 1.35;
    color: var(--ink);
    font-weight: 500;
  }}

  .poll-val {{
    font-family: var(--font-mono);
    font-size: 64px;
    font-weight: 700;
    color: var(--alarm);
    margin-top: 28px;
  }}

  .poll-sub {{
    font-size: 18px;
    color: var(--dim);
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-top: 8px;
  }}

  /* Slide 2: Funding contrast */
  .funding-split {{
    display: grid;
    grid-template-columns: 1.05fr 1fr;
    gap: 72px;
    align-items: center;
  }}

  .nih-stack {{
    display: flex;
    flex-direction: column;
    gap: 44px;
    padding-right: 48px;
    border-right: 1px solid var(--border);
  }}

  .nih-row-label {{
    font-size: 22px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 10px;
  }}

  .nih-bar-wrap {{
    height: 22px;
    background: var(--surface);
    border-radius: 4px;
    overflow: hidden;
    margin-top: 14px;
  }}

  .nih-bar-fill {{
    height: 100%;
    border-radius: 4px;
  }}

  .daly-panel {{
    display: flex;
    flex-direction: column;
    gap: 32px;
  }}

  .panel-title {{
    font-size: 22px;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--muted);
  }}

  .daly-row {{
    display: grid;
    grid-template-columns: 200px 1fr 140px;
    align-items: center;
    gap: 24px;
  }}

  .daly-name {{
    font-size: 28px;
    font-weight: 600;
    color: var(--ink);
  }}

  .daly-track {{
    height: 36px;
    background: var(--surface);
    border-radius: 6px;
    overflow: hidden;
  }}

  .daly-fill {{
    height: 100%;
    border-radius: 6px;
  }}

  .daly-num {{
    font-family: var(--font-mono);
    font-size: 38px;
    font-weight: 700;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}

  /* Slide 3: Jason's Story */
  .story-center {{
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: center;
    gap: 36px;
    max-width: 1480px;
  }}

  .story-tag {{
    font-family: var(--font-mono);
    font-size: 20px;
    color: var(--alarm);
    border: 1px solid var(--alarm);
    background: var(--alarm-soft);
    padding: 10px 20px;
    border-radius: 6px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
  }}

  /* Slide 4: Ebola timeline + 7-1-7 tail */
  .ebola-wrap {{
    display: flex;
    flex-direction: column;
    gap: 64px;
  }}

  .timeline-box {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 44px 52px;
  }}

  .tl-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 36px;
  }}

  .tl-track {{
    position: relative;
    height: 6px;
    background: var(--border);
    border-radius: 3px;
    margin: 56px 0 42px 0;
  }}

  .tl-fill {{
    position: absolute;
    left: 0;
    top: 0;
    height: 6px;
    width: 100%;
    background: linear-gradient(90deg, #4B5565 0%, #4B5565 34%, var(--alarm) 100%);
    border-radius: 3px;
  }}

  .tl-nodes {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 24px;
  }}

  .tl-node {{
    position: relative;
  }}

  .tl-date {{
    font-family: var(--font-mono);
    font-size: 24px;
    font-weight: 700;
    color: var(--ink);
  }}

  .tl-day {{
    font-family: var(--font-mono);
    font-size: 18px;
    color: var(--muted);
    margin-top: 4px;
  }}

  .tl-desc {{
    font-size: 22px;
    color: var(--muted);
    margin-top: 10px;
    line-height: 1.3;
  }}

  .tail-box {{
    display: grid;
    grid-template-columns: 340px 1fr 340px;
    gap: 48px;
    align-items: center;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 36px 52px;
  }}

  .tail-bar-track {{
    position: relative;
    height: 44px;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }}

  .tail-median {{
    position: absolute;
    left: 0;
    top: 0;
    bottom: 0;
    width: 3.8%;
    min-width: 14px;
    background: #5A667A;
  }}

  .tail-span {{
    position: absolute;
    left: 3.8%;
    right: 0;
    top: 0;
    bottom: 0;
    background: linear-gradient(90deg, rgba(229,72,77,0.22), var(--alarm));
  }}

  /* Slide 5: Senegal quote */
  .quote-wrap {{
    max-width: 1520px;
    padding-left: 48px;
    border-left: 6px solid var(--alarm);
  }}

  .quote-text {{
    font-size: 62px;
    font-weight: 600;
    line-height: 1.24;
    letter-spacing: -0.02em;
    color: var(--ink);
  }}

  .quote-source {{
    margin-top: 40px;
    font-size: 26px;
    color: var(--muted);
    font-family: var(--font-mono);
  }}

  /* Slide 6: Live demo (title only) */
  .demo-only {{
    align-items: center;
    justify-content: center;
    text-align: center;
  }}

  .demo-title {{
    font-size: 148px;
    font-weight: 700;
    letter-spacing: -0.04em;
    color: var(--ink);
  }}

  .demo-dot {{
    display: inline-block;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--alarm);
    margin-right: 32px;
    vertical-align: middle;
  }}

  /* Slide 7: Benchmark */
  .placeholder-banner {{
    align-self: flex-start;
    font-family: var(--font-mono);
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.1em;
    color: var(--alarm);
    background: var(--alarm-soft);
    border: 1px solid var(--alarm);
    padding: 10px 20px;
    border-radius: 6px;
    margin-bottom: 32px;
  }}

  .bench-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 32px 56px;
  }}

  .bench-row {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 32px 36px;
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}

  .bench-task {{
    font-size: 26px;
    font-weight: 600;
    color: var(--ink);
  }}

  .bench-sub {{
    font-size: 18px;
    color: var(--muted);
    margin-top: 6px;
  }}

  .bench-bars {{
    display: flex;
    flex-direction: column;
    gap: 16px;
  }}

  .bar-line {{
    display: grid;
    grid-template-columns: 150px 1fr 110px;
    align-items: center;
    gap: 18px;
  }}

  .bar-tag {{
    font-family: var(--font-mono);
    font-size: 17px;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}

  .bar-track {{
    height: 28px;
    background: var(--bg);
    border-radius: 5px;
    overflow: hidden;
  }}

  .bar-fill {{
    height: 100%;
    border-radius: 5px;
  }}

  .bar-fill.neutral {{ background: var(--bar-neutral); }}
  .bar-fill.alarm {{ background: var(--alarm); }}

  .placeholder-stripe {{
    background-image: repeating-linear-gradient(
      -45deg,
      rgba(255,255,255,0.12) 0px,
      rgba(255,255,255,0.12) 8px,
      transparent 8px,
      transparent 16px
    );
  }}

  .bar-num {{
    font-family: var(--font-mono);
    font-size: 26px;
    font-weight: 700;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}

  /* Slide 8: Workflow */
  .wf-grid {{
    display: grid;
    grid-template-columns: 560px 80px 1fr;
    align-items: center;
    gap: 24px;
  }}

  .wf-source {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 36px;
  }}

  .wf-code {{
    font-family: var(--font-mono);
    font-size: 19px;
    line-height: 1.55;
    color: var(--ink);
    white-space: pre;
    margin-top: 20px;
  }}

  .wf-arrow {{
    text-align: center;
    font-family: var(--font-mono);
    font-size: 56px;
    color: var(--alarm);
  }}

  .wf-targets {{
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}

  .wf-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 28px 36px;
    display: grid;
    grid-template-columns: 240px 1fr;
    gap: 28px;
    align-items: center;
  }}

  .wf-sys {{
    font-size: 32px;
    font-weight: 700;
    color: var(--ink);
  }}

  .wf-stat {{
    font-family: var(--font-mono);
    font-size: 22px;
    color: var(--alarm);
    margin-top: 6px;
  }}

  .wf-detail {{
    font-family: var(--font-mono);
    font-size: 19px;
    color: var(--muted);
    line-height: 1.5;
  }}

  /* Slide 9: Two-phase plan */
  .phase-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 56px;
  }}

  .phase-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 56px 52px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 540px;
  }}

  .phase-card.phase-two {{
    border-color: var(--alarm);
  }}

  .phase-num {{
    font-family: var(--font-mono);
    font-size: 22px;
    letter-spacing: 0.16em;
    text-transform: uppercase;
  }}

  .phase-title {{
    font-size: 72px;
    font-weight: 700;
    letter-spacing: -0.03em;
    margin-top: 18px;
  }}

  .phase-points {{
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 22px;
    margin-top: 40px;
    font-size: 30px;
    color: var(--muted);
    line-height: 1.3;
  }}

  /* Slide 10: Ask */
  .ask-wrap {{
    display: flex;
    flex-direction: column;
    gap: 44px;
    max-width: 1480px;
  }}

  .ask-items {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 40px;
  }}

  .ask-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 40px 44px;
  }}

  .ask-card-title {{
    font-size: 34px;
    font-weight: 700;
    color: var(--ink);
  }}

  .ask-card-sub {{
    font-size: 24px;
    color: var(--muted);
    margin-top: 14px;
    line-height: 1.4;
  }}
</style>
</head>
<body>
<div id="viewport">
  <main id="deck" data-poll-url="{safe_poll_url}">

    <!-- SLIDE 1: POLL RESULTS -->
    <section class="slide active" data-slide="1">
      <div class="eyebrow"><span class="accent-dot"></span>01 / Room Poll</div>
      <div class="slide-body">
        <div class="poll-frame-wrap">
          <iframe id="poll-iframe" class="poll-iframe" title="Live Room Poll"></iframe>
          <div id="poll-fallback" class="poll-fallback">
            <div>
              <div class="display-title">What did this room guess?</div>
            </div>
            <div class="poll-grid">
              <div class="poll-card">
                <div class="poll-q">NIH cancer vs pneumonia funding ratio</div>
                <div>
                  <div class="poll-val">TBD</div>
                  <div class="poll-sub">Saturday morning poll</div>
                </div>
              </div>
              <div class="poll-card">
                <div class="poll-q">Weeks before 2014 Ebola was identified</div>
                <div>
                  <div class="poll-val">TBD</div>
                  <div class="poll-sub">Saturday morning poll</div>
                </div>
              </div>
              <div class="poll-card">
                <div class="poll-q">Longest detection tail in 7-1-7 study</div>
                <div>
                  <div class="poll-val">TBD</div>
                  <div class="poll-sub">Saturday morning poll</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">Configure live poll via ?poll=URL or build.py --poll-url; offline fallback shown when unset.</div>
    </section>

    <!-- SLIDE 2: FUNDING CONTRAST -->
    <section class="slide" data-slide="2">
      <div class="eyebrow"><span class="accent-dot"></span>02 / The Neglect Gap</div>
      <div class="slide-body">
        <div class="funding-split">
          <div class="nih-stack">
            <div class="panel-title">NIH RCDC Spending (FY2025)</div>
            <div>
              <div class="nih-row-label">Cancer</div>
              <div class="hero-num">$7.85B</div>
              <div class="nih-bar-wrap"><div class="nih-bar-fill" style="width:100%; background:#4A5568;"></div></div>
            </div>
            <div>
              <div class="nih-row-label accent">Pneumonia (49x less)</div>
              <div class="hero-num accent">$159M</div>
              <div class="nih-bar-wrap"><div class="nih-bar-fill" style="width:2.02%; min-width:14px; background:var(--alarm);"></div></div>
            </div>
          </div>
          <div class="daly-panel">
            <div class="panel-title">G20 Research Funding per DALY (Head et al.)</div>
            <div class="daly-row">
              <div class="daly-name muted">HIV / AIDS</div>
              <div class="daly-track"><div class="daly-fill" style="width:100%; background:#3A4556;"></div></div>
              <div class="daly-num muted">$772</div>
            </div>
            <div class="daly-row">
              <div class="daly-name muted">Tuberculosis</div>
              <div class="daly-track"><div class="daly-fill" style="width:20.2%; background:#4A5568;"></div></div>
              <div class="daly-num muted">$156</div>
            </div>
            <div class="daly-row">
              <div class="daly-name muted">Malaria</div>
              <div class="daly-track"><div class="daly-fill" style="width:16.2%; background:#4A5568;"></div></div>
              <div class="daly-num muted">$125</div>
            </div>
            <div class="daly-row">
              <div class="daly-name accent">Pneumonia</div>
              <div class="daly-track"><div class="daly-fill" style="width:4.3%; min-width:14px; background:var(--alarm);"></div></div>
              <div class="daly-num accent">$33</div>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">Sources: NIH RePORT RCDC FY2025 ($7,853M vs $159M); Head et al., Lancet Global Health 2020 (r = 0.30).</div>
    </section>

    <!-- SLIDE 3: JASON STORY SLOT -->
    <section class="slide" data-slide="3">
      <div class="eyebrow"><span class="accent-dot"></span>03 / First Contact</div>
      <div class="slide-body">
        <div class="story-center">
          <div class="story-tag">Jason Story Slot</div>
          <div class="display-title">Months waiting for a referral in the US.</div>
          <div class="display-title muted">Now picture a village with one volunteer and a phone.</div>
        </div>
      </div>
      <div class="caption">Sub-Saharan Africa accounted for 58% of the 4.9M global under-five deaths in 2024 (UNICEF / UN IGME).</div>
    </section>

    <!-- SLIDE 4: EBOLA TIMELINE + 7-1-7 TAIL -->
    <section class="slide" data-slide="4">
      <div class="eyebrow"><span class="accent-dot"></span>04 / Pandemics Live in the Tail</div>
      <div class="slide-body">
        <div class="ebola-wrap">
          <div class="timeline-box">
            <div class="tl-header">
              <div class="panel-title">Guinea Ebola Outbreak Detection Timeline (WHO)</div>
              <div class="mid-num accent">~12 WEEKS</div>
            </div>
            <div class="tl-track"><div class="tl-fill"></div></div>
            <div class="tl-nodes">
              <div class="tl-node">
                <div class="tl-date">26 Dec 2013</div>
                <div class="tl-day">Day 0</div>
                <div class="tl-desc">Index child falls ill in Meliandou (31 households)</div>
              </div>
              <div class="tl-node">
                <div class="tl-date">24 Jan 2014</div>
                <div class="tl-day">Week 4</div>
                <div class="tl-desc">Health post alerts district to 5 fatal cases</div>
              </div>
              <div class="tl-node">
                <div class="tl-date">13 Mar 2014</div>
                <div class="tl-day">Week 11</div>
                <div class="tl-desc">Ministry of Health issues first national alert</div>
              </div>
              <div class="tl-node">
                <div class="tl-date accent">21-22 Mar 2014</div>
                <div class="tl-day accent">Week 12</div>
                <div class="tl-desc">Institut Pasteur confirms Zaire ebolavirus</div>
              </div>
            </div>
          </div>

          <div class="tail-box">
            <div>
              <div class="panel-title">7-1-7 Median</div>
              <div class="big-num">6 d</div>
              <div class="tl-day">54% within 7 days</div>
            </div>
            <div>
              <div class="panel-title" style="margin-bottom:14px;">Detection Range Across 41 Outbreaks (5 Countries)</div>
              <div class="tail-bar-track">
                <div class="tail-median"></div>
                <div class="tail-span"></div>
              </div>
              <div class="tl-day" style="margin-top:12px;">61% of detection bottlenecks occurred at the health facility level</div>
            </div>
            <div style="text-align:right;">
              <div class="panel-title accent">Tail</div>
              <div class="big-num accent">157 d</div>
              <div class="tl-day">Where pandemics start</div>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">Sources: WHO Origins of the 2014 Ebola Epidemic; Bochner et al., Lancet Global Health 2023 (PMC10156425).</div>
    </section>

    <!-- SLIDE 5: SENEGAL CHW QUOTE -->
    <section class="slide" data-slide="5">
      <div class="eyebrow"><span class="accent-dot"></span>05 / Why Voice-First</div>
      <div class="slide-body">
        <div class="quote-wrap">
          <div class="quote-text">
            "The community-based surveillance model faces challenges such as limited training for CHWs, <span class="accent">literacy barriers</span> [...] CHWs also reported the need for broader disease coverage, <span class="accent">better reporting tools</span> and stronger logistical support."
          </div>
          <div class="quote-source">WHO TDR Implementation Study, Matam Region, Senegal (Oct 2025)</div>
        </div>
      </div>
      <div class="caption">Talk, do not fill out forms: voice removes literacy friction and captures structured surveillance data.</div>
    </section>

    <!-- SLIDE 6: LIVE DEMO (TITLE ONLY) -->
    <section class="slide" data-slide="6">
      <div class="eyebrow">06 / Live Demo</div>
      <div class="slide-body demo-only">
        <div class="demo-title"><span class="demo-dot"></span>LIVE DEMO</div>
      </div>
      <div class="caption"></div>
    </section>

    <!-- SLIDE 7: BENCHMARK CHART -->
    <section class="slide" data-slide="7">
      <div class="eyebrow"><span class="accent-dot"></span>07 / Better on Your Data, Measured</div>
      <div class="slide-body">
        {bench_body}
      </div>
      <div class="caption">{html.escape(bench_caption)}</div>
    </section>

    <!-- SLIDE 8: WORKFLOW SLIDE -->
    <section class="slide" data-slide="8">
      <div class="eyebrow"><span class="accent-dot"></span>08 / Fits Real Workflows</div>
      <div class="slide-body">
        <div class="wf-grid">
          <div class="wf-source">
            <div class="panel-title">One Structured Case Record</div>
            <div class="wf-code">{{
  "village": "Meliandou",
  "patient": {{
    "ref": "pseudonym-df72",
    "age_years": 2, "sex": "F",
    "household_ref": "hh-22"
  }},
  "symptoms": [
    "fever", "vomiting",
    "bleeding gums"
  ],
  "rdt_malaria": "negative",
  "events": ["funeral"],
  "signals": [
    "out_of_protocol",
    "household_cluster"
  ]
}}</div>
          </div>
          <div class="wf-arrow">-&gt;</div>
          <div class="wf-targets">
            <div class="wf-card">
              <div>
                <div class="wf-sys">WHO Go.Data</div>
                <div class="wf-stat">65 countries</div>
              </div>
              <div class="wf-detail">POST /api/outbreaks/{{id}}/cases + /relationships<br>visualId, geoLocation, exposure events, riskLevel</div>
            </div>
            <div class="wf-card">
              <div>
                <div class="wf-sys">DHIS2 Tracker</div>
                <div class="wf-stat">75+ national HIS</div>
              </div>
              <div class="wf-detail">POST /api/tracker (40% of world population)<br>Event program, GPS point, signal dataElements</div>
            </div>
            <div class="wf-card">
              <div>
                <div class="wf-sys">HL7 FHIR R4</div>
                <div class="wf-stat">0 validator errors</div>
              </div>
              <div class="wf-detail">Transaction Bundle (4.0.1, official HL7 validator)<br>Patient [PSEUDED], Encounter, Condition, Observation</div>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">Pseudonyms only; audio and transcripts never leave the device; 20/20 FHIR bundles pass HL7 validation.</div>
    </section>

    <!-- SLIDE 9: TWO-PHASE PLAN -->
    <section class="slide" data-slide="9">
      <div class="eyebrow"><span class="accent-dot"></span>09 / Two-Phase Rollout</div>
      <div class="slide-body">
        <div class="phase-grid">
          <div class="phase-card">
            <div>
              <div class="phase-num muted">Phase 1</div>
              <div class="phase-title">Trust</div>
              <ul class="phase-points">
                <li>Voice-first clinical assistant on MedGemma 2 E4B</li>
                <li>Tuned on African-accented medical speech and clinical QA</li>
                <li>Works offline-first; queues records until signal returns</li>
              </ul>
            </div>
          </div>
          <div class="phase-card phase-two">
            <div>
              <div class="phase-num accent">Phase 2</div>
              <div class="phase-title accent">Surveillance</div>
              <ul class="phase-points">
                <li>Every consult emits one pseudonymous case record</li>
                <li>Zero-touch export to Go.Data, DHIS2, and FHIR R4</li>
                <li>Pooled household and event graph flags clusters in days</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">Aid workers adopt it for daily care; ministries get early cluster detection as a byproduct.</div>
    </section>

    <!-- SLIDE 10: ASK -->
    <section class="slide" data-slide="10">
      <div class="eyebrow"><span class="accent-dot"></span>10 / Frontier Sentinel</div>
      <div class="slide-body">
        <div class="ask-wrap">
          <div class="display-title">Better care in the village.<br><span class="accent">Earlier warning for the world.</span></div>
          <div class="ask-items">
            <div class="ask-card">
              <div class="ask-card-title">NGO Field Partners</div>
              <div class="ask-card-sub">Pilot voice-first consults with community health worker teams in sub-Saharan Africa.</div>
            </div>
            <div class="ask-card">
              <div class="ask-card-title">Global Health &amp; Biosecurity Reviewers</div>
              <div class="ask-card-sub">Audit our held-out benchmarks, WHO follow-up checklists, and Go.Data / DHIS2 integrations.</div>
            </div>
          </div>
        </div>
      </div>
      <div class="caption">github.com/Jason-Latz/frontier-sentinel | Health Frontier NYC | Dec 5, 2026</div>
    </section>

    <div class="counter" id="counter">01 / 10</div>
  </main>
</div>

<script>
(function() {{
  const deck = document.getElementById("deck");
  const slides = Array.from(document.querySelectorAll(".slide"));
  const counter = document.getElementById("counter");
  const total = slides.length;
  let current = 0;

  function fitDeck() {{
    const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    deck.style.transform = "scale(" + scale + ")";
  }}

  function showSlide(idx) {{
    current = Math.max(0, Math.min(total - 1, idx));
    slides.forEach((s, i) => s.classList.toggle("active", i === current));
    counter.textContent = String(current + 1).padStart(2, "0") + " / " + String(total).padStart(2, "0");
    if (window.location.hash !== "#" + (current + 1)) {{
      history.replaceState(null, "", "#" + (current + 1));
    }}
  }}

  // Optional live poll URL via ?poll=... or build-time data-poll-url
  const params = new URLSearchParams(window.location.search);
  const pollUrl = params.get("poll") || deck.getAttribute("data-poll-url") || "";
  if (pollUrl && (pollUrl.startsWith("http://") || pollUrl.startsWith("https://"))) {{
    const iframe = document.getElementById("poll-iframe");
    const fallback = document.getElementById("poll-fallback");
    iframe.src = pollUrl;
    iframe.style.display = "block";
    fallback.style.display = "none";
  }}

  document.addEventListener("keydown", function(e) {{
    if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") {{
      e.preventDefault();
      showSlide(current + 1);
    }} else if (e.key === "ArrowLeft" || e.key === "PageUp") {{
      e.preventDefault();
      showSlide(current - 1);
    }} else if (e.key === "Home") {{
      e.preventDefault();
      showSlide(0);
    }} else if (e.key === "End") {{
      e.preventDefault();
      showSlide(total - 1);
    }}
  }});

  document.addEventListener("click", function(e) {{
    if (e.target.closest("a, button, iframe")) return;
    showSlide(current + 1);
  }});

  window.addEventListener("hashchange", function() {{
    const n = parseInt(window.location.hash.replace("#", ""), 10);
    if (!Number.isNaN(n) && n >= 1 && n <= total) {{
      showSlide(n - 1);
    }}
  }});

  window.addEventListener("resize", fitDeck);
  fitDeck();

  const initial = parseInt(window.location.hash.replace("#", ""), 10);
  showSlide(!Number.isNaN(initial) && initial >= 1 && initial <= total ? initial - 1 : 0);
}})();
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Frontier Sentinel HTML pitch deck.")
    parser.add_argument("--poll-url", default="", help="Optional default live poll URL for Slide 1.")
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR, help="Directory with Contract 3 JSON files.")
    parser.add_argument("--out", type=Path, default=OUT_HTML, help="Output HTML path.")
    args = parser.parse_args()

    html_text = render_deck(poll_url=args.poll_url, results_dir=args.results_dir)
    if "\u2014" in html_text:
        raise SystemExit("ERROR: em dash detected in generated HTML.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_text, encoding="utf-8")
    n_res = len(load_benchmark_results(args.results_dir))
    mode = f"{n_res} real result file(s)" if n_res else "PLACEHOLDER bars"
    print(f"Built {args.out} ({len(html_text):,} bytes, benchmark: {mode})")


if __name__ == "__main__":
    main()
