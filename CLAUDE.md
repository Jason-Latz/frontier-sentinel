# Frontier Sentinel

Jason's solo build for the Health Frontier NYC hackathon (General Catalyst, 148 Lafayette St, 12th fl).
**Submit the GitHub repo by 12:30 pm ET Sat Dec 5, 2026** (hard deadline 1:00 pm). 3-minute screen-share demo.

Read before working: `docs/status.md` (current state, live URLs, decisions; read first), `docs/results.md` + `results/ledger.json` (every number, with sources), `docs/plan.md` (v2 product, benchmark, demo, timeline; wins over context.md),
`docs/workstreams.md` (parallel sessions, gates), `docs/contracts.md` (shared JSON shapes),
`docs/context.md` (the original spec), `docs/demo.md` (what we are building toward),
`docs/decisions.md` (Jason's preferences and what was rejected and why), `docs/event.md` (rules, schedule, credits).

## What it is (v2, Fri 9:30 pm; see docs/plan.md)
A voice-first medical assistant for aid workers in sub-Saharan Africa on MedGemma 2 (released 2026-12-03),
fine-tuned and benchmarked to beat stock MedGemma 2 on African-accented medical speech and African clinical
questions. Every conversation leaves a structured case record exported to Go.Data, DHIS2 and FHIR and pooled
into an outbreak graph that flags clusters early (pandemic prevention). Phase 1 trust, phase 2 surveillance.

## How to work with Jason here
- He dictates by voice; read for meaning. He is the speaker and owns the demo and pitch.
- He wants to understand the system fully: explain concepts plainly when he asks.
- Impressive demo + impressive problem is the bar. Text-only felt lame to him.
- Check prior work before calling anything novel (we were burned by "novel" ideas that already existed).
- Usage matters: compact commands, load only what the task needs. Subagents use `model: "sonnet"`.
- Do not git commit unless he asks. No em dashes in prose.
- Protect his sleep: he slept badly Thu; bed ~9:30-10 pm Fri at Josh's. Long jobs run on Modal overnight.

## Write it down as you go (P0, Claude and Codex alike)
A chat can die at any moment (usage limit, crash, compaction), so nothing may live only in chat. Codex's overnight
session (Dec 5) ran out of usage with half its numbers unsaved.
- Every number you report (score, cost, credit balance, run time, loss) goes into `results/ledger.json` in the same
  turn you report it, with `src` pointing at the result file and field it came from. Save the result file first; use
  `src: "chat"` only when no file exists. `python3 results/check_ledger.py` must pass.
- Every decision, instruction from Jason (budgets, targets, approvals), run launched or failed, and lesson goes into
  `docs/status.md` (or `docs/decisions.md`) as it happens. `docs/results.md` is the readable view of the ledger.
- Write before you reply, not at the end of the session. If you would lose it when the chat stopped, it isn't done.

## Scope guardrail
Defensive public-health tool only. Detect "doesn't fit known patterns" from symptoms; never characterize,
design or model specific pathogens' properties. Synthetic patients only, no real patient data.

## Layout
- `docs/`: HQ-owned spec, plan, status, demo, decisions, facts (`problems.md`, `neglect-data.md`), contracts, workstreams.
- `app-ios/` iPhone app; `assistant/` Modal `/consult` (MedGemma 2); `server/` + `dashboard/` live dashboard;
  `exporters/` Go.Data/DHIS2/FHIR; `bench/` benchmark + LoRA (Modal); `results/` benchmark JSON;
  `surveillance/` detection benchmark; `poll/` audience poll; `pitch/` facts, script, HTML deck.
- Each dir has `STATUS.md` with its gate command. Tools: `.venv/bin/modal`, `.venv/bin/hf`, `uv` (Homebrew).
- Modal: usage cap $220, spend limit $0 (credits $230; never charge Jason). Secrets: Modal `huggingface-secret`; `.env` (gitignored).
