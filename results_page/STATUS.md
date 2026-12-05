# Results page

**Done:** The Apple Health light layout puts medical-word recall first, with
confidence whiskers and Sentinel highlighted, then the paired head-to-head
table. Score tables, checkpoints, learning curves and the accent-filtered
transcript comparison remain below. The page reads the committed score files
at runtime and uses no external assets.

**Gate:** From the repo root, run `uv run --with pytest python -m pytest -q results_page`.
To open the page in Chrome, run `python -m http.server` and open `/results_page/`.

**On stage:** "The dots show how often each system gets medical words right.
The whiskers show uncertainty. The next table compares Sentinel directly
against each Whisper on the same clips. This is a transcription benchmark,
not a test of clinical safety."
