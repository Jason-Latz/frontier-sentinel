# Sentinel speech benchmark

From the repository root, run `python -m http.server` and open
<http://localhost:8000/results_page/>. The browser reads the repository's
benchmark files directly. No build, backend, or external browser libraries are needed.

- **Twin:** `results/twin/scores.json` is a model-keyed object. The clip picker
  joins `meta.json` to the Whisper, MedGemma, and combination JSONL files on
  `i`. The Twin score caption counts clips present in every scored model's
  JSONL, including Gemma. The accent filter changes the transcript view only.
- **Sentinel:** Add `results/sentinel/scores.json` to the served checkout. Each
  model is a top-level object with a `wer` key and the same proportion fields
  as Twin. The format also supports optional `everyday_ci_lo/hi`,
  `wer_ci_lo/hi`, model `n_clips`, and `meta.n_clips` for the set.
  Supply training logs as `learning_curves[variant] = [{step, loss}]` and
  checkpoint metadata as `checkpoints[variant] = [{tag, step, of, model}]`.
  The checkpoint's `model` key points to a top-level score object. The page
  shows those rows in the checkpoint table rather than duplicating them.
  Missing counts or metrics are marked as not reported, never inferred from Twin.
- **Highlights:** `rare_words.json` is derived from Twin references with the
  Twin scorer's word normalization and [wordfreq](https://github.com/rspeer/wordfreq)
  classification. It contains only single words. Rebuild the lookup if the
  Twin references change:

  ```sh
  uv run --with jiwer --with wordfreq==3.1.1 python -m results_page.prepare_rare_words
  ```

Run the loader gate from the repository root with Node.js on PATH:

```sh
uv run --with pytest python -m pytest -q results_page
```

It runs the actual browser loader and highlight functions against committed Twin
data and a synthetic Sentinel score object.
