# Workstream 1 Status: Benchmark Data and Harness (`bench/`)

Last updated: 2026-12-04 (Fri ~22:10 ET)
Branch: `devin/bench`

## Done
1. **Project setup (`bench/pyproject.toml`, Python 3.12, `uv`)**: Installed and verified `frontier-bench` package, CLI (`frontier-bench prepare`, `frontier-bench plot`), Contract 3 schema (`schema.py`), and 15 unit tests.
2. **Task 1 (AfriMed-QA v2 text benchmark, `text_afrimedqa.py`)**:
   - Loader tries canonical gated `intronhealth/afrimedqa_v2` when `HF_TOKEN` is set, and falls back to the public ungated mirror `afrimedqa/afrimedqa_v2` (`afri_med_qa_15k_v2.4_phase_2_15275.csv`, CC-BY-SA-4.0, identical 15,275 rows).
   - **MedGemma 1 overlap removal**: MedGemma 1 technical report (arXiv:2507.05201, Table 1 and Section 2.1.1) states it trained on 1,003 examples from the AfriMed-QA `train` split. In AfriMed-QA v2, `split == 'train'` has 9,372 rows: 8,366 crowdsourced consumer queries (no `correct_answer` labels) plus **877 crowdsourced SAQs + 129 crowdsourced MCQs = 1,006** non-consumer-query train items (matching the 1,003 pool after minor filtering).
   - Method: Excluded all 9,372 official `split == 'train'` rows from evaluation, removed any exact or 5-gram Jaccard (>= 0.6) near-duplicates against official train, filtered to single-answer expert MCQs (3,600 clean items after removing 310 multi-answer MCQs), and stratified-split 80/20 by `(specialty, region_specific)` with hard zero-overlap assertions.
   - **Sizes**: LoRA train = **2,878** MCQs (105 `region_specific`), held-out test = **712** MCQs (722 before dropping 10 near-duplicates of LoRA train items, HQ fix Fri 11:35 pm) (27 `region_specific`). Zero ID or text overlap verified.
3. **Task 2 (Fresh held-out African clinical benchmark, `text_iyawobench.py`)**:
   - Selected **IyawoBench v1.0** (`anthoniooladimeji11-coder/iyawobench`, arXiv:2605.23465, released May 22, 2026, **CC BY 4.0**).
   - **Sizes**: **200** synthetic clinical vignettes across 8 febrile illness categories (`Bacterial Meningitis`, `Cerebral Malaria`, `Pneumonia`, `Sepsis`, `Severe Malaria`, `Severe Pneumonia`, `Typhoid Fever`, `Uncomplicated Malaria`), derived from statistical distributions of 1,200 real encounters at 19 primary health centres in Oyo State, Nigeria (generated April 2026). Triage distribution: `REFER_NOW` 100, `REFER_TODAY` 60, `TREAT_HERE` 40.
   - **Why it is clean**: Released May 2026 (0 GitHub stars, 0 citations), absent from MedGemma 1 (2025) and not named in MedGemma 2 training disclosures. Used strictly as held-out test only and NEVER used in training. Scores both 3-class triage accuracy and critical safety score (never downgrading `REFER_NOW` to `TREAT_HERE`).
4. **Task 3 (WHO IDSR / CEBS follow-up question benchmark, `followups.py`, `src/frontier_bench/assets/followups_scenarios.json`)**:
   - Grounded in WHO Technical Guidelines for Integrated Disease Surveillance and Response (IDSR, 3rd ed., 2019) and WHO/Africa CDC CEBS case-investigation checklists.
   - **Sizes**: **40** synthetic rule-labelled CHW scenarios (**15 train**, **25 held-out test** including **6 non-infectious negative controls** such as laceration, ankle sprain, routine antenatal visit, osteoarthritis, contact dermatitis, and well-child immunization).
   - **Categories**: `household_illness`, `funerals`, `sick_dead_animals`, `travel`, `health_facility_visits`.
   - **Scorer**: Deterministic regex/pattern matcher mapping JSON or free-text questions to the 5 categories; computes micro Precision/Recall/F1, macro F1, exact match rate, and `irrelevant_question_rate` on negative controls so spamming all 5 questions is penalized.
5. **Task 4 (AfriSpeech-Dialog medical speech eval, `speech_afrispeech.py`, `src/frontier_bench/assets/lexicons.json`)**:
   - Loaded open `intronhealth/afrispeech-dialog` (CC-BY-NC-SA-4.0, no `HF_TOKEN` needed).
   - **Sizes**: 20 medical dialogues across 6 Nigerian accents (~2.07 hours). 17 of 20 carry `MM:SS:CS` timestamps (3 untimestamped Hausa dialogues excluded from 30s-capped E4B eval). Split strictly by **whole conversation** (zero speaker/dialogue leakage) into:
     - LoRA train: **11 conversations** (Hausa, Idoma, Isoko, Urhobo) -> **154** audio segments (<= 28s, safely under MedGemma 2 E4B's 30s audio cap).
     - Held-out test: **6 conversations** (Hausa, Ijaw, Isoko, Yoruba, testing unseen accents Yoruba and Ijaw) -> **61** audio segments (<= 28s).
   - **Metrics**: Standard WER (`jiwer`) plus word-aligned Term Error Rate on **medical terms** (268 test occurrences, written to Contract 3 `medical_term_error_rate`), **African names** (6 test occurrences), **African places** (4 test occurrences), and combined entities (278 occurrences).
6. **Task 5 (Modal eval + LoRA fine-tuning scripts + chart generator)**:
   - `modal_scripts/common.py`: Modal app, Python 3.12 GPU image (`transformers>=5.15.0`, `peft`, `trl`, `faster-whisper`, `librosa`), persistent volume `frontier-sentinel-vol`, MedGemma 2 E4B text + <=30s 16 kHz audio inference helpers.
   - `modal_scripts/eval_stock.py`: Evaluates stock `google/medgemma-2-E4B-it` on all 4 held-out test sets + `whisper-large-v3` baseline on AfriSpeech-Dialog, writing Contract 3 `results/<model>_<task>.json`. Supports `--smoke-test` (1 audio clip + 1 text question).
   - `modal_scripts/finetune_lora.py`: LoRA fine-tunes `google/medgemma-2-E4B-it` on TRAIN splits ONLY (2,878 AfriMed-QA MCQs + 15 follow-up scenarios + 154 AfriSpeech-Dialog audio segments) with hard `assert_no_test_leakage` guard before step 0.
   - `modal_scripts/eval_tuned.py`: Evaluates the saved LoRA adapter on the same 4 held-out test sets, writes `results/medgemma-2-e4b-tuned_*.json`, and renders `results/benchmark.png`.

## Blockers (for running Modal jobs)
1. `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET` are not yet set in this environment (`modal setup` not run).
2. `HF_TOKEN` is not yet set locally or as Modal secret `huggingface-secret` (required to pull gated `google/medgemma-2-E4B-it` weights and optionally gated `intronhealth/afrimedqa_v2`).

## Next (once tokens are set)
```bash
cd bench

# 1. Create Modal secret with your Hugging Face token (with MedGemma 2 license accepted)
uv run --python 3.12 --extra modal modal secret create huggingface-secret HF_TOKEN=$HF_TOKEN

# 2. Smoke test MedGemma 2 E4B (1 text question + 1 audio clip)
uv run --python 3.12 --extra modal modal run modal_scripts/eval_stock.py --smoke-test

# 3. Run full stock baseline eval (MedGemma 2 E4B on all 4 tasks + Whisper large-v3 on speech)
uv run --python 3.12 --extra modal modal run modal_scripts/eval_stock.py --tasks all

# 4. LoRA fine-tune MedGemma 2 E4B on train splits only (enforces zero test overlap)
uv run --python 3.12 --extra modal modal run modal_scripts/finetune_lora.py --epochs 2

# 5. Evaluate fine-tuned adapter on all 4 held-out test sets and generate results/benchmark.png
uv run --python 3.12 --extra modal modal run modal_scripts/eval_tuned.py::eval_tuned_main --tasks all
```

## Gate Command and Last Output
Offline harness gate command:
```bash
cd bench && uv run --python 3.12 ruff check src tests modal_scripts && uv run --python 3.12 pytest -v && uv run --python 3.12 frontier-bench prepare --out-dir /tmp/frontier_bench_prepared
```
Last output (2026-12-04):
- `ruff check src tests modal_scripts`: All checks passed (0 errors).
- `pytest -v`: **15 passed in 0.47s**.
- `frontier-bench prepare`: Downloaded all public datasets and verified splits (AfriMed-QA v2 2,878 train / 712 test; IyawoBench v1.0 200 held-out test; WHO IDSR follow-ups 15 train / 25 test; AfriSpeech-Dialog 11 train convs / 154 segs, 6 test convs / 61 segs).

Full workstream gate (`results/*.json` + `results/benchmark.png`): pending Modal + HF tokens to run `eval_stock.py`, `finetune_lora.py`, and `eval_tuned.py`.

## Plain-English Explanation for Stage
"Before claiming our model helps aid workers, we built a four-part benchmark on real African clinical data and never let training touch a single test item. First, we cleaned AfriMed-QA by stripping out the entire official training split that MedGemma 1 likely saw, leaving 712 held-out expert questions. Second, we added IyawoBench, a brand-new May 2026 set of 200 Nigerian primary-care fever cases to test triage accuracy and whether the model ever misses an emergency referral. Third, we built a WHO surveillance follow-up test that rewards asking about sick family members, funerals, dead animals, travel, and clinic visits when a fever looks dangerous, while penalizing irrelevant questions on routine injuries. Fourth, we held out six full doctor-patient conversations from AfriSpeech-Dialog across Nigerian accents to measure word error rate plus error rate on African names, places, and medical terms. Then we LoRA fine-tuned MedGemma 2 E4B strictly on the separate training splits and measured stock versus tuned side by side."
