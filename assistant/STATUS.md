# assistant/ STATUS (Devin, branch devin/assistant)

## What it is
`POST /consult` (contract 2), the endpoint the iPhone app calls. Modal app `frontier-sentinel-assistant`
(FastAPI via `modal.asgi_app`) serving `google/medgemma-2-E4B-it` on one L4 (or A10G).

Per request: ffmpeg turns the upload (m4a or wav) into 16 kHz mono; E4B transcribes it in chunks of at most
30 s (call 1); E4B returns one strict JSON object with the spoken answer and the case record fields (call 2).
Python then repairs the JSON if needed, computes `signals` from the fields with fixed rules (never by the
model), picks follow-up questions from the five WHO IDSR categories (household illness, funerals, sick or dead
animals, travel, health facility visits) only when the rules say they are relevant (max 3, env
`MAX_FOLLOW_UPS`), stores the record in a `modal.Dict`, and POSTs it to `DASHBOARD_URL/records`.
A follow-up answer that carries `record_id` + `question` updates the same record (yes to "anyone else sick at
home" adds `household_cluster`, yes to funerals adds a funeral event, yes to animals adds `animal_die_off`).
Spoken answers drop any sentence naming a specific pathogen and always add a referral when danger signs exist.
If the model output is garbage or the GPU call fails, the app still gets HTTP 200 with a safe answer and a
minimal keyword-built record. `answer_audio_url` is empty (the app speaks on device).

## Sync a record with audio
Send multipart `POST /consult` with `record` (a JSON case record as a form text field) and `audio` (the
recording for that case). The server needs the original `record_id` and retains the case's timestamp and
reporter, location and pseudonymous identity metadata. It drafts the transcript with
[Whisper large-v3](https://huggingface.co/openai/whisper-large-v3), then MedGemma listens to the same audio
and fixes the draft using the [overnight benchmark prompt](../bench/modal_scripts/sentinel_overnight.py).
It extracts the clinical fields and recalculates the signals from the corrected transcript before saving
and forwarding the rebuilt record. The response has the usual consult shape. The sync path does not save
the uploaded audio. The record carries the corrected `transcript` and the Whisper draft as `transcript_draft` (omitted when they match), so the dashboard can show what the fixer changed.

If correction or extraction fails, nothing is forwarded. The sync caller should keep the record queued
on a response with `record: null` and an `error`, even when the HTTP status is OK.
With the fixer adapter configured, new audio reports also get the accuracy pass. Text consults and audio
follow-ups skip it.
The current iPhone on-device outbox posts records directly to the dashboard without audio. It does not
invoke this pass until a client opts into the multipart sync request.

## Done
- `frontier_assistant/`: audio.py (ffmpeg, chunking), jsonfix.py (fences, trailing commas, Python literals,
  smart quotes, truncated output), clinical.py (signals, IDSR follow-up rules, answer safety), prompts.py,
  pipeline.py (create + follow-up update), dashboard.py (best-effort forward), api.py (never 500),
  medgemma.py (adapted from bench/modal_scripts/common.py).
- `modal_app.py`: GPU class, `@modal.enter` loads the model once, LoRA when `USE_ADAPTER=1` and the adapter
  dir exists (`model_id` medgemma-2-e4b-tuned, else medgemma-2-e4b-stock), audio saved to the volume.
- `scripts/call_consult.py` (sends the app's synthetic_field_report.m4a, optional follow-up),
  `scripts/serve_local.py` (same API with a rule-based stand-in model, no GPU).
- Follow-up rules checked against bench/src/frontier_bench/assets/followups_scenarios.json (40 scenarios):
  recall 1.00, precision 0.99, all negative controls get no questions.

## Gate
`cd assistant && uv run --python 3.12 pytest -q` (model mocked; real m4a through ffmpeg; real server/ dashboard
app in-process for the forward test).
The record-sync tests use mocked models and the synthetic audio fixture. No GPU inference was run.
Real GPU smoke call: NOT run yet. No MODAL_TOKEN_ID in the Devin VM, so HQ deploys from Jason's Mac (below).

## Consult latency sprint

The tuned first-report and record-sync paths batch the existing chunks in one fp16 Whisper call, preserve
their order, and skip the fixer for blank drafts. All-blank consult audio still falls back to MedGemma
transcription; all-blank sync fails without forwarding. The fixer uses
`min(256, ceil(1.5 * draft_tokens) + 32)` without changing the training prompt. JSON extraction stays at 700 tokens.
`ASSISTANT_GPU` defaults to L4; A10G and L40S are optional and the resolved setting is exposed in `/healthz`.
Modal logs one timing line per request without changing the response.

From `assistant/`, run `uv run --python 3.12 python scripts/profile_consult.py --runs 11`.
Medians in milliseconds, with real ffmpeg decoding and mocked inference and forwarding.
The three-chunk case includes one blank draft. The baseline uses sequential Whisper calls and fixes all chunks.

| Stage | 1 chunk before | 1 chunk after | 3 chunks before | 3 chunks after |
| --- | ---: | ---: | ---: | ---: |
| Decode | 44.77 | 72.73 | 61.33 | 60.62 |
| Whisper | 10.08 | 10.10 | 30.25 | 14.09 |
| Fixer | 12.07 | 12.09 | 36.21 | 24.14 |
| Fallback transcription | 0.00 | 0.00 | 0.00 | 0.00 |
| Extraction | 15.13 | 15.17 | 15.13 | 15.12 |
| Persist/forward | 2.07 | 2.07 | 2.07 | 2.06 |
| Total | 84.78 | 112.69 | 146.15 | 116.76 |

The one-chunk decode time varied between runs despite unchanged code. The mock uses fixed generation delays;
it verifies which work runs, not GPU speed or model accuracy. No GPU was available in this VM; no deployment
or hardware comparison was run.

## Deploy (HQ, from Jason's Mac, repo root)
```bash
# 1. HF secret (skip if bench already created it); token must have accepted the MedGemma 2 license
.venv/bin/modal secret create huggingface-secret HF_TOKEN=hf_xxx
# 2. Deploy (dashboard URL from server/modal_app.py deploy; MIN_CONTAINERS=1 keeps one warm L4 for the demo)
cd assistant
DASHBOARD_URL=https://<workspace>--frontier-sentinel-dashboard-web.modal.run \
MIN_CONTAINERS=1 ../.venv/bin/modal deploy modal_app.py
#    optional: USE_ADAPTER=1 ADAPTER_PATH=/vol/checkpoints/medgemma-2-e4b-lora (where finetune_lora.py saves;
#    default ADAPTER_PATH is /vol/adapters/latest), ASSISTANT_GPU=A10G, DASHBOARD_API_KEY=... if the dashboard has one
# 3. Smoke test (first cold start downloads the model once into the volume, then loads; allow a few minutes)
curl https://<workspace>--frontier-sentinel-assistant.modal.run/healthz
python3 scripts/call_consult.py https://<workspace>--frontier-sentinel-assistant.modal.run --followup "Is anyone else sick at home?"
# 4. iPhone app Settings: turn Mock off, Server URL = https://<workspace>--frontier-sentinel-assistant.modal.run
# After the demo: MIN_CONTAINERS=0 ../.venv/bin/modal deploy modal_app.py   (stop paying for the warm GPU)
```
`modal serve modal_app.py` gives a temporary `...-frontier-sentinel-assistant-dev.modal.run` URL instead.
Env vars are read on the machine running `modal deploy` and passed into the container.
Set `RECORD_FIXER_ADAPTER_PATH=/vol/sentinel/ckpt/fixer/final` to load the overnight fixer LoRA for the
correction step only. Leave it unset to use stock MedGemma for correction. This option does not load
separate audio tower weights. Whisper loads lazily on the first request that uses the accuracy pass.

## Next
- Real smoke call on Modal and record the latency; tune prompts on the real E4B output.
- Warm the endpoint before the demo (the app times out after 120 s and queues the request as offline).

## Blockers / notes for HQ
- Dashboard `POST /records` treats a repeated `record_id` as a duplicate and ignores it, so follow-up updates
  (for example the new `household_cluster` signal) reach the dashboard but do not change it. Needs an upsert in
  server/ (not my dir). The app card does update.
- L4 speed is untested; 2 E4B calls per request with up to ~700 JSON tokens may take 15 to 40 s on an L4.
  If too slow for the demo, use `ASSISTANT_GPU=A10G` or a larger GPU, or warm it and keep reports short.
- Records carry one extra key, `updated_at`, on follow-up updates (app and dashboard ignore unknown keys).

## On stage (plain English)
"The phone sends my voice to MedGemma 2 in the cloud. It writes down what I said, tells me what to do in two or
three sentences, and fills in a case record. The warning flags on that record are set by fixed WHO-style rules,
not by the AI, and it only asks the outbreak questions WHO uses, like funerals or sick animals, when the
symptoms call for them. Each answer updates the same record and lands on the district map."
