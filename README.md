# Frontier Sentinel

**Offline voice triage for community health workers, with a live map that flags clusters of related cases.** Workers can speak a report and review the resulting case record on an iPhone, even without a signal. When connectivity returns, Sentinel syncs the report and uses a fine-tuned MedGemma 2 model to correct the transcript.

[Why this is technically hard and what we measured](docs/technical-merit.md) · [Live outbreak map](https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run) · [Speech results and transcript comparisons](https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/results_page/) · [Assistant API docs (POST /consult)](https://jason-latz--frontier-sentinel-assistant.us-east.modal.run/docs)

[**94.29% medical-word recall**](results/ledger.json) on 1,000 held-out AfriSpeech clips, **4.36 percentage points above stock Whisper large-v3**. This measures transcription, not triage accuracy.

## See it in action

<p>
  <a href="app-ios/screenshots/05_review.png"><img src="app-ios/screenshots/05_review.png" width="17%" alt="iPhone: review the structured case record before sending"></a>
  <a href="app-ios/screenshots/08_queued_no_signal.png"><img src="app-ios/screenshots/08_queued_no_signal.png" width="17%" alt="iPhone: the case record is queued while offline"></a>
  <a href="dashboard/screenshot.png"><img src="dashboard/screenshot.png" width="60%" alt="Outbreak dashboard: a map of linked synthetic cases and a cluster alert"></a>
</p>

Review the case on the phone, queue it when offline, and see linked cases on the map. All screenshots show synthetic cases; click any image to enlarge it.

## How it works

![The iPhone answers offline with MedGemma 2 and queues the audio and case record. On reconnect, the server drafts a transcript with Whisper large-v3, corrects it with fine-tuned MedGemma 2 and rebuilds the case record. Records feed the outbreak map and can be exported to DHIS2, Go.Data and FHIR.](docs/architecture.svg)

If correction or forwarding fails, the app can send the locally built record to the dashboard. The dashboard shows the original and corrected transcripts side by side.

## Run it

Use synthetic reports only. For a local preview, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js. From the repo root, start the map server:

```sh
cd server && uv run uvicorn sentinel.app:app
```

In a second terminal at the repo root, seed synthetic cases on the local server, open [localhost:8000](http://localhost:8000/), then send the case that triggers the alert:

```sh
node dashboard/tools/live-demo.mjs seed
# Open the map and wait for "Watching linked cases".
node dashboard/tools/live-demo.mjs arrive
```

| Also try | Quick start from the repo root |
| --- | --- |
| iPhone | On macOS, open `app-ios/FrontierSentinel.xcodeproj` in Xcode and run the FrontierSentinel scheme. Follow the [on-device setup](app-ios/ONDEVICE.md#build-and-run) to install the stock LiteRT-LM model. |
| Local assistant | With FFmpeg installed and the local map running, run `cd assistant && DASHBOARD_URL=http://localhost:8000 uv run python scripts/serve_local.py`. This uses a stand-in, not the trained model. In another terminal, run `python3 assistant/scripts/call_consult.py http://localhost:8090` to send the bundled synthetic report. |
| Exporters | Run `cd exporters && uv run fs-export samples/records/case-01.json` to print DHIS2, Go.Data and FHIR payloads without posting them. |
| Local speech results | With the map server running, open [localhost:8000/results_page/](http://localhost:8000/results_page/). |

## Held-out speech results

All systems were scored on the same **1,000 held-out AfriSpeech clips**. For medical-word recall (2,387-word lexicon), a reference term counts if it appears anywhere in the transcript, even if the full clinical meaning is not preserved.

| System | Word error rate ↓ | Rare-word recall ↑ | Medical-word recall ↑ |
| --- | ---: | ---: | ---: |
| Stock MedGemma 2 | 41.29% | 63.24% | 86.07% |
| Stock Whisper large-v3 | 33.15% | 67.55% | 89.93% |
| Whisper large-v3 + stock MedGemma 2 fixer | 26.30% | 70.76% | 91.83% |
| AfriSpeech-tuned Whisper medium | **17.04%** | 76.06% | 91.68% |
| **Sentinel: Whisper large-v3 + trained MedGemma 2 fixer** | 17.19% | **78.36%** | **94.29%** |

**Head to head:** Sentinel minus each baseline, in percentage points (paired 95% bootstrap intervals over clips).

| Baseline | Word error rate ↓ | Rare-word recall ↑ | Medical-word recall ↑ |
| --- | ---: | ---: | ---: |
| Stock Whisper large-v3 | -15.96 (-22.21 to -10.58) | +10.81 (+9.58 to +11.95) | **+4.36 (+3.18 to +5.49)** |
| AfriSpeech-tuned Whisper medium | +0.15 (-3.70 to +4.32) | +2.30 (+0.75 to +3.86) | **+2.61 (+1.10 to +4.04)** |

Sentinel recalls more medical words than either Whisper baseline. Overall word error rate shows no clear difference against tuned Whisper. [Raw scores](results/sentinel/scores.json) · [Results ledger](results/ledger.json)

## Limits

- **Research prototype, not clinical guidance.** Held-out speech scores are not triage or record accuracy. Cluster alerts are demonstrated with synthetic cases, not validated in the field.
- **Offline is not upload-free.** The phone needs the stock model installed to answer offline. Fine-tuned correction needs connectivity, and synced audio is uploaded and stored server-side. Export payloads use pseudonyms and omit audio and transcripts.
- **Exports are formats, not live integrations.** Destination-specific mappings and deployment are still needed.
