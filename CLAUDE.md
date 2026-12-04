# Frontier Sentinel

Jason's solo build for the Health Frontier NYC hackathon (General Catalyst, 148 Lafayette St, 12th fl).
**Submit the GitHub repo by 12:30 pm ET Sat Dec 5, 2026** (hard deadline 1:00 pm). 3-minute screen-share demo.

Read before working: `docs/context.md` (the full spec), `docs/demo.md` (what we are building toward),
`docs/decisions.md` (Jason's preferences and what was rejected and why), `docs/event.md` (rules, schedule, credits).

## What it is
A model distilled from Google's MedGemma 2 (released 2026-12-03) small enough to run offline on a cheap phone.
It triages sick children by the WHO IMCI protocol AND flags cases that fit no known condition; flags pool into
a district map that detects clusters of the unexplained early (natural spillover, "Disease X").
Technical core: big model to tiny model (the size ladder). Demo core: phone in airplane mode.

## How to work with Jason here
- He dictates by voice; read for meaning. He is the speaker and owns the demo and pitch.
- He wants to understand the system fully: explain concepts plainly when he asks.
- Impressive demo + impressive problem is the bar. Text-only felt lame to him.
- Check prior work before calling anything novel (we were burned by "novel" ideas that already existed).
- Usage matters: compact commands, load only what the task needs. Subagents use `model: "sonnet"`.
- Do not git commit unless he asks. No em dashes in prose.
- Protect his sleep: he slept badly Thu; bed ~9:30-10 pm Fri at Josh's. Long jobs run on Modal overnight.

## Scope guardrail
Defensive public-health tool only. Detect "doesn't fit known patterns" from symptoms; never characterize,
design or model specific pathogens' properties. Synthetic patients only, no real patient data.

## Layout
- `docs/`: spec, demo script, decisions and preferences, prior work, event facts, handoff prompt.
- No code yet; the build starts in the next chat.
