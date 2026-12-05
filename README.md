# Frontier Sentinel

**Sentinel is a voice-first assistant for community health workers in sub-Saharan Africa, powered by MedGemma 2. Every conversation becomes a structured case record, corrected at sync for outbreak detection.**

[Live outbreak map](https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run) · [Speech results and transcript comparisons](https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/results_page/) · [Assistant API docs (POST /consult)](https://jason-latz--frontier-sentinel-assistant.us-east.modal.run/docs)

## How it works

![The iPhone answers offline with MedGemma 2 and queues the audio and case record. On reconnect, the server drafts a transcript with Whisper large-v3, corrects it with fine-tuned MedGemma 2 and rebuilds the case record. Records feed the outbreak map and can be exported to DHIS2, Go.Data and FHIR.](docs/architecture.svg)

The map links related cases and shows what Whisper heard next to the corrected transcript. If correction or forwarding fails, the app can send its locally built record directly to the dashboard.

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

## Run it

Run commands from the repo root in separate terminals as needed. Use synthetic reports only.

| Part | Quick start |
| --- | --- |
| iPhone | On macOS, open `app-ios/FrontierSentinel.xcodeproj` in Xcode, select the FrontierSentinel scheme and run on an iPhone or simulator. Follow the [on-device setup](app-ios/ONDEVICE.md#build-and-run) to install the stock LiteRT-LM model. |
| Outbreak map | `cd server && uv run uvicorn sentinel.app:app`, then open [localhost:8000](http://localhost:8000/). In another terminal, `cd server && uv run python -m sentinel.replay` streams synthetic cases. |
| Assistant | With FFmpeg installed and the local map running: `cd assistant && DASHBOARD_URL=http://localhost:8000 uv run python scripts/serve_local.py`. This uses a stand-in, not the trained model. For GPU inference, use the live API or the [Modal setup](assistant/STATUS.md#deploy-hq-from-jasons-mac-repo-root) with the fixer adapter. |
| Synthetic consult | `python assistant/scripts/call_consult.py http://localhost:8090` sends the bundled synthetic recording to the local assistant. |
| Exporters | `cd exporters && uv run fs-export samples/records/case-01.json` prints DHIS2, Go.Data and FHIR payloads without posting them. |
| Results browser | With the local map server running, open [localhost:8000/results_page/](http://localhost:8000/results_page/). |

## Limits

- **Research prototype, not clinical guidance.** Held-out speech scores are not triage or record accuracy. Cluster alerts are demonstrated with synthetic cases, not validated in the field.
- **Offline is not upload-free.** The phone needs the stock model installed to answer offline. Fine-tuned correction needs connectivity, and synced audio is uploaded and stored server-side. Export payloads use pseudonyms and omit audio and transcripts.
- **Exports are formats, not live integrations.** Destination-specific mappings and deployment are still needed.
