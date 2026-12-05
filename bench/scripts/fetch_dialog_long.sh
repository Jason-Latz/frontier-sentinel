#!/bin/bash
# Download every Dialog system's predictions (dialog_0, dialog_test, dialog_long windows) for score_dialog_long.py.
set -u
cd "$(dirname "$0")/../.."
D=results/sprint/dialog_long; mkdir -p $D
get() { .venv/bin/modal volume get frontier-sentinel-vol "sentinel/$1" "$D/$2" --force >/dev/null 2>&1 || rm -f "$D/$2"; }
cp results/sprint/dialog/refs.json $D/refs.json
get data/dialog_long.json windows.json
for m in robello medium large; do
  get draft_${m}_dialog/dialog_0.all.jsonl ${m}_alone.dialog_0.jsonl
  get draft_${m}_dialog/dialog_long.all.jsonl ${m}_alone.dialog_long.jsonl
  get eval/sprint-dialog-${m}-fixer/dialog_0.jsonl ${m}_plus_fixer.dialog_0.jsonl
  get eval/sprint-dialog-${m}-fixer/dialog_long.jsonl ${m}_plus_fixer.dialog_long.jsonl
done
for n in t1_robello t2_robello_outbreak t3_two_draft t4_dialog; do
  get eval/sprint-dialog-$n/dialog_0.jsonl $n.dialog_0.jsonl
  get eval/sprint-dialog-$n/dialog_long.jsonl $n.dialog_long.jsonl
done
get eval/sprint-t4-dialog/dialog_test.jsonl t4_dialog.dialog_test.jsonl
get draft_robello_prompt_dialog/dialog_0.all.jsonl robello_prompt_alone.dialog_0.jsonl
get eval/sprint-dialog-prompt-frozen/dialog_0.jsonl robello_prompt_plus_fixer.dialog_0.jsonl
for f in cv_b cv_c; do
  get eval/sprint-dialog-t4_$f/dialog_$f.jsonl t4_$f.dialog_$f.jsonl
  get eval/sprint-dialog-t4_$f/dialog_long.jsonl t4_$f.windows.jsonl
  get eval/sprint-dialog-t5_$f/dialog_$f.jsonl t5_$f.dialog_$f.jsonl
  get eval/sprint-dialog-t5_$f/dialog_long.jsonl t5_$f.windows.jsonl
done
# T5 fold a (the 6 held-out conversations) has its own files, like T4's t4_dialog.
get eval/sprint-dialog-t5_a/dialog_test.jsonl t5_dialog.dialog_test.jsonl
get eval/sprint-dialog-t5_a/dialog_long.jsonl t5_dialog.dialog_long.jsonl
# Cross-validated T4: each conversation fixed by the fold model that never heard it.
python3 - "$D" <<'PY'
import json, sys
from pathlib import Path
D = Path(sys.argv[1])
refs = json.loads((D / "refs.json").read_text())
rest = sorted({m["speaker"] for m in refs if not m["held_out_split"]})
rd = lambda p: [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
for t in ("t4", "t5"):
    fold = {m["id"]: f"{t}_dialog" if m["held_out_split"] else (f"{t}_cv_b" if m["speaker"] in rest[:6] else f"{t}_cv_c")
            for m in refs}
    rows = rd(D / f"{t}_dialog.dialog_test.jsonl") + rd(D / f"{t}_cv_b.dialog_cv_b.jsonl") + rd(D / f"{t}_cv_c.dialog_cv_c.jsonl")
    if len(rows) == len(refs):
        (D / f"{t}_crossval.dialog_0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        src = {f"{t}_dialog": D / f"{t}_dialog.dialog_long.jsonl", f"{t}_cv_b": D / f"{t}_cv_b.windows.jsonl",
               f"{t}_cv_c": D / f"{t}_cv_c.windows.jsonl"}
        win = [r for k, p in src.items() for r in rd(p) if fold[r["id"].split("__")[0]] == k]
        if win:
            (D / f"{t}_crossval.dialog_long.jsonl").write_text("".join(json.dumps(r) + "\n" for r in win))
    print(t, "crossval rows", len(rows), "of", len(refs))
PY
wc -l $D/*.jsonl
