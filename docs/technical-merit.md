# Technical merit

Frontier Sentinel is a voice-first assistant for community health workers (CHWs) in sub-Saharan Africa. It answers on the phone with no signal, then uses the server to correct the transcript and feed a live outbreak map. This page says what is hard about that, what we measured, and where the limits are. Every number below comes from [`results/ledger.json`](../results/ledger.json) or the file named beside it; run `python3 results/check_ledger.py` to re-check the ledger against its result files.

## Why it matters

Early outbreak signals start as a worker describing a sick person out loud, in an accent and vocabulary that general speech models handle badly: village names, drug names, disease names. If the transcript is wrong, the case record is wrong, and a cluster of related cases stays invisible. Our detection simulation (below) puts a number on what linking per-patient CHW records could buy: weeks of earlier warning. This is a defensive tool: it flags symptom clusters that do not fit known patterns and never characterizes or models any pathogen. All patients are synthetic.

## What is technically hard

**1. Accented clinical speech is a low-resource problem.** Stock recognizers lose rare medical words on African-accented English. A rare-word metric and a medical-term lexicon expose this where plain word error rate (WER) hides it.

**2. Two passes, because one model cannot do both jobs.** Whisper large-v3 (or a clinical Whisper) gives a strong draft. Our fine-tuned MedGemma 2 "fixer" (LoRA) then re-listens to the audio and the draft together and repairs names and drug terms. The recognizer supplies coverage, the audio-conditioned LLM supplies domain knowledge. The fixer improved every recognizer we tried (table 2).

**3. Leakage control.** Training uses 16,000 human clips plus 2,000 synthetic ones; neither overlaps the evaluation splits by clip ID or speaker ([docs/status.md](status.md)). The 1,000-clip test set was not used for model selection; selection ran on 300 dev clips. The conversation benchmark is cross-validated by conversation, so a conversation is only ever fixed by a model that never saw it. Intervals are paired bootstraps over clips, speakers or conversations ([docs/results.md](results.md)).

**4. A 4B multimodal model on a phone.** MedGemma 2 E4B runs on-device through LiteRT-LM with GPU decode, so advice works with no connectivity ([app-ios/ONDEVICE.md](../app-ios/ONDEVICE.md)).

**5. Offline-first sync that never loses a record.** The phone queues the audio and structured case record locally and syncs on reconnect. If server-side correction fails, the app can still send the locally built record to the dashboard ([README](../README.md)).

**6. Free speech into structured, standard data.** Each conversation becomes a case record that exports to Go.Data, DHIS2 and FHIR R4. Exporters reject anything but a pseudonym as patient reference, validate every payload (FHIR with `fhir.resources` R4 models), use deterministic ids so a re-export updates rather than duplicates, and never export transcripts or audio ([exporters/STATUS.md](../exporters/STATUS.md)).

## Results

### 1. Held-out AfriSpeech clinical clips (1,000 clips)

Source: [README](../README.md), [docs/results.md](results.md), [results/sentinel/scores.json](../results/sentinel/scores.json). Sentinel here is Whisper large-v3 plus the trained fixer.

| System | WER | Rare-word recall | Medical-word recall |
| --- | ---: | ---: | ---: |
| Stock Whisper large-v3 | 33.15% | 67.55% | 89.93% |
| AfriSpeech-tuned Whisper medium | 17.04% | 76.06% | 91.68% |
| **Sentinel** | 17.19% | 78.36% | 94.29% |

Paired 95% intervals, Sentinel minus baseline, percentage points:

| Baseline | WER | Rare-word recall | Medical-word recall |
| --- | ---: | ---: | ---: |
| Stock Whisper large-v3 | -15.96 (-22.21 to -10.58) | +10.81 (+9.58 to +11.95) | +4.36 (+3.18 to +5.49) |
| AfriSpeech-tuned Whisper medium | +0.15 (-3.70 to +4.32) | +2.30 (+0.75 to +3.86) | +2.61 (+1.10 to +4.04) |

Against stock Whisper the gains are clear on every metric. Against the AfriSpeech-tuned recognizer, WER is a tie; rare-word and medical-word recall are higher with intervals above zero.

### 2. The fixer improves every recognizer (same 1,000 clips)

Source: [docs/results.md](results.md). The fixer was not retrained per recognizer.

| Recognizer | WER alone | WER with fixer | Rare-word recall alone to fixed |
| --- | ---: | ---: | ---: |
| Stock Whisper large-v3 | 33.15% | 17.19% | 67.55% to 78.36% |
| AfriSpeech-tuned Whisper medium | 17.04% | 13.06% | 76.06% to 81.23% |
| robello (best public clinical Whisper) | 16.47% | 12.78% | 79.45% to 81.41% |

### 3. Real recorded medical conversations (AfriSpeech-Dialog)

Ledger key `sprint.dialog_crossval`; source `results/sprint/dialog/scores_crossval_all17.json` (see [docs/results.md](results.md)). 17 conversations, 215 segments, 732 medical terms, 3-fold cross-validation by conversation.

| System | Medical-term errors (of 732) | WER |
| --- | ---: | ---: |
| robello alone | 102 | 17.34% |
| robello + conversation-tuned fixer | 83 | 16.35% |

19 fewer medical-term errors, conversation-paired 95% CI 10 to 29 fewer (-29 to -10), with lower WER.

### 4. On-device latency (iPhone 16 Pro, GPU backend)

Source: [app-ios/ONDEVICE.md](../app-ios/ONDEVICE.md). New-case answer (44 tokens): first token 1.19 s, 17.6 tok/s decode, 4.37 s from button release to full answer including 0.69 s of speech-to-text. Follow-up (29 tokens): 2.98 s. Model load is 2.6 to 4.1 s after the first launch (130.7 s once, to compile GPU kernels).

### 5. Outbreak detection simulation (SYNTHETIC)

Source: [surveillance/STATUS.md](../surveillance/STATUS.md), `surveillance/results/headline.json`. 900 simulated cluster worlds and 200 null worlds, false alarms matched at no more than 0.1 per district-month. Everything here is simulated.

| Detector | Median days, first case to alert |
| --- | ---: |
| Status quo (weekly facility totals) | 55 |
| Linked CHW records (our engine) | 28 |

Linked records alert a median 21 days earlier (IQR 9 to 38) than the status quo and earlier in 84% of worlds. The chance of alerting before 30 cases is 0.92 versus 0.20. With CHW coverage at 40% the paired gain falls to 14.5 days.

### 6. Synthetic outbreak-word set (SYNTHETIC speech, 240 clips)

Source: [docs/results.md](results.md). Eval-only voices and sentence templates, made with text-to-speech. Share of outbreak terms recovered: robello alone 65.4%, robello + fixer 82.4%; tuned medium + fixer 83.6%. Disease names never seen in training: 54.9% to 90.2% with the fixer on robello drafts.

## Limits

- **Read-speech medical-word gains are small.** On the best recognizer the fixer moves medical-term errors from 39 to 35 of 565. Against the tuned-medium baseline, the net gain of 6 words has a 95% interval that includes zero (-1.09 to 3.18 pp). The conversation gains in table 3 are significant; the read-speech medical-word gains are not.
- **Conversation test is small.** 17 conversations, so the interval rests on few clusters. Two segments longer than 29 s were cut for every system.
- **Synthetic sets are synthetic.** The outbreak-word set is generated speech, the fixer may have heard some of its place names in its own synthetic training clips, and the detection simulation and all cases on the map are simulated. Alerts are not validated in the field.
- **We built the eval.** Subset, normalization, lexicon and rare-word metric are ours; rare-word recall credits a word found anywhere in the clip. Development and test clips share 61 speakers (training overlaps neither).
- **Where the fine-tuned model runs.** The fixer runs on the Modal server, not the phone. Offline, the phone uses stock MedGemma 2 E4B, and server-side correction needs connectivity.
- **Transcription, not triage.** Speech scores are not triage or record accuracy. This is a research prototype, not clinical guidance.
- **Exports are formats, not live integrations.** Destination-specific mappings and deployment are still needed.
