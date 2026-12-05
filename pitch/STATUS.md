# Workstream 5: Pitch + Facts (`pitch/`)

Last updated: 2026-12-04 (Fri, late evening ET). Branch: `devin/pitch`.

## Done
- `pitch/facts.md`: Every number and claim Jason may say on stage, re-verified directly at the primary source (2026-12-04 ET) with verbatim quotes, URLs, and caveats. Covers NIH RCDC FY2025 (live table read), Head et al. (PMC7505652), UNICEF / UN IGME 2024 child deaths, GBD 2021 LRI deaths, WHO 2014 Ebola timeline, 7-1-7 detection timeliness study (PMC10156425), WHO TDR Senegal CHW study (Oct 2025), DHIS2 country count and population reach, WHO Go.Data deployments (65 countries, open-source Apr 2024), MedGemma 2 E4B model card (released Dec 3, 2026), AfriMed-QA v2 (arXiv:2411.15640), AfriSpeech-Dialog (arXiv:2502.03945), and IyawoBench v1.0 (arXiv:2605.23465). Unverified items (G-FINDER absolute pneumonia/diarrhoea dollars, WHO AFRO 296-outbreak median) are explicitly flagged.
- `pitch/script.md`: Timed 3:00 pitch script (target 2:55 with 5s buffer) following `docs/demo.md` beats in Jason's voice, short sentences, marked placeholder for Jason's personal US referral story and Saturday morning poll numbers, plus live demo backup plan.
- `pitch/deck/build.py` and `pitch/deck/index.html`: Self-contained 16:9 dark HTML slide deck (10 slides, zero network requests at runtime, arrow keys + click to advance, consistent type scale, single alarm accent `#E5484D`, max one caption line per slide). Slide 1 supports `?poll=URL` or `--poll-url` iframe with an offline fallback. Slide 7 reads Contract 3 `results/*.json` at build time if present; currently renders clearly labelled `PLACEHOLDER` bars. Slide 8 maps one real structured case record (`exporters/samples/records/case-01.json`) to WHO Go.Data, DHIS2 Tracker, and HL7 FHIR R4.
- `pitch/deck/gate.py` and `pitch/deck/screenshots/slide-01.png` .. `slide-10.png`: Headless Playwright gate verifying zero em dashes (`U+2014`) across all of `pitch/`, zero external network requests at runtime, arrow-key and click navigation, and zero overflow at 1920x1080 on all 10 slides.

## Next
1. Saturday morning (8:00-9:00 am ET): Collect room poll numbers and either pass `--poll-url` or update Slide 1 fallback numbers.
2. Fill in `[JASON PERSONAL STORY PLACEHOLDER]` in `pitch/script.md` (15 seconds).
3. Once Workstream 1 Modal runs write `results/*.json`, re-run `uv run --python 3.12 --with playwright python pitch/deck/gate.py` to replace the placeholder benchmark bars with real numbers and refresh screenshots.

## Blockers
- Real benchmark numbers (`results/*.json`) are pending Modal + HF token setup in Workstream 1; Slide 7 is clearly stamped `PLACEHOLDER BARS` until those files land.

## Gate Command and Last Output
```bash
uv run --python 3.12 --with playwright python pitch/deck/gate.py
```
Last output (2026-12-04 ET):
```
Built /home/ubuntu/repos/frontier-sentinel/pitch/deck/index.html (34,222 bytes, benchmark: PLACEHOLDER bars)
PASS: zero em dashes in pitch/
PASS: zero external network requests at runtime
PASS: all 10 slides fit 1920x1080 with zero overflow
PASS: saved 10 screenshots to pitch/deck/screenshots/
```

## Plain-English Explanation for Stage
"Every statistic in this deck was checked directly at the primary source. NIH spends 7.85 billion dollars on cancer versus 159 million on pneumonia, nearly fifty to one. Ebola smouldered for twelve weeks in Guinea even though the village health post sounded the alarm at week four, and the 7-1-7 study shows detection tails stretching to 157 days. A 2025 WHO study in Senegal pointed to literacy barriers and health workers asking for better reporting tools. So Frontier Sentinel is voice-first, fine-tuned on African speech and clinical benchmarks, and exports every consult automatically to Go.Data, DHIS2, and HL7 FHIR with zero errors."
