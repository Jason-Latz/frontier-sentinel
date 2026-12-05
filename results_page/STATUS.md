# Results page

**Done:** Static score tables, checkpoint scores and learning curves, and an accent-filtered Twin transcript comparison. The page reads scores and transcripts directly from the served checkout.

**Next:** Put the overnight score file at `results/sentinel/scores.json` when available. The page does not ship with real Sentinel scores.

**Gate:** From the repo root, run `python -m http.server` and open `/results_page/`. Chrome showed the Twin scores and side-by-side highlights, and changing the accent updated the clip picker, count, and transcript. The Sentinel table, checkpoint table, and learning curve were also checked in Chrome with the synthetic fixture.

```text
$ uv run --with pytest --with jiwer --with wordfreq==3.1.1 python -m pytest -q results_page
.                                                                        [100%]
1 passed in 0.04s
```

**On stage:** "This table shows how often each model gets rare and everyday words right. Below it you can see exactly which words each model got or missed on the same clip. This is a transcription benchmark, not a test of clinical safety."
