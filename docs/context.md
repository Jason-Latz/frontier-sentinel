# Spec: Frontier Sentinel (written 2026-12-04 ~5 pm ET, before the build)

Sharpened at 6:20 pm: `plan.md` replaces the Timeline and Cut list below and refines the idea; where they differ, `plan.md` wins.

## The problem
- New diseases mostly spill over from animals in places where the first person to see a sick patient is a
  community health worker (CHW) with a cheap Android phone and often no signal.
- The 2014 West Africa Ebola outbreak began with a child in Guinea in Dec 2013 and was not identified until
  March 2014 (~3 months).
- CHWs follow the WHO IMCI checklist for the common child killers (pneumonia, malaria, diarrhea). Something new
  gets filed as "probably malaria" and nobody notices for weeks.
- The best open medical model, MedGemma 2 (Google, 2026-12-03), ships a phone model (E4B) that coverage says
  needs ~12 GB+ device RAM; CHW phones have ~2-4 GB. Crane AI's EaseHealth field study in Uganda (MedGemma 4B,
  offline) named phone RAM as its main scaling barrier. VERIFY the 12 GB figure on the model card.

## The idea
1. Triage: a small offline model classifies a child by IMCI (classify + treat/refer).
2. Notice: it also scores how well the case fits ANY known protocol category. Low fit = flagged.
3. Pool: flags sync when there is signal; a district dashboard runs space-time cluster detection on the
   unexplained (Poisson excess per village-week). Pitch to ministries: flags land in DHIS2, the open-source
   system most low-income health ministries run.
4. Optional: breath counting from phone video (fast breathing for age is THE IMCI pneumonia criterion; CHWs
   miscount). Optional: One Health note extraction (animal die-offs).
Key line: a model that knows the normal diseases precisely can tell when something is not normal.

## Technical core: big model to tiny model
- Data: synthetic cases. Code generates structured cases from IMCI rules and assigns the label (answer key);
  the teacher LLM only rewrites each as a messy CHW note. Labels from code, wording from the model.
- Two case types: normal (IMCI-covered, ~3,000) and unexplained (fit no category). HOLD OUT some unexplained
  KINDS from training entirely; test the fit score only on never-seen kinds, or we just taught it a new class.
- Teacher: MedGemma 2 26B MoE on Modal (H100). Fallback: MedGemma 4B / Claude via API.
- Students, the size ladder: MedGemma 2 E4B, Gemma 3 1B, Gemma 3 270M. LoRA fine-tune on Modal.
- Quantize to 4-bit GGUF; run on the Mac (llama.cpp/MLX) and on the iPhone in airplane mode (PocketPal app
  loads custom GGUF; VERIFY tonight).
- Tool calling (new in MedGemma 2): WHO danger-sign rules as deterministic functions the model must call, so
  safety decisions are never left to the tiny model alone.
- Fit score = trained "doesn't fit" flag + low top-class probability. Metric: AUROC on held-out normal vs
  never-seen unexplained kinds.

## Metrics for the final slide
- Triage agreement with the IMCI answer key, per model size (base vs distilled).
- Fit-score AUROC on never-seen unexplained kinds.
- Size ratio teacher:student (target "100x smaller") and memory vs a cheap phone's budget.

## Timeline (Fri Dec 4 to Sat Dec 5, ET)
- Fri 5-8 pm (venue, doors close 8:00): Modal credits + `modal setup`; HF token + accept Gemma/MedGemma
  licenses; smoke test MedGemma 2; IMCI rules + case generator; start teacher note generation.
- Fri ~9:30 pm (Josh's): launch fine-tunes on Modal, sleep.
- Sat 8:00-11:30: eval + size ladder chart; quantize + Mac + iPhone; fit score; cluster sim + map; slide.
- Sat 11:30-12:30: rehearse x3, record backup video, push repo, submit by 12:30.

## Risks and fallbacks
- MedGemma 2 is a day old; tooling may break: fall back to MedGemma 4B + Gemma 3 immediately.
- Tiny model not accurate enough: still a finding ("1B is the smallest safe size and still fits").
- iPhone app will not load the model: demo on Mac with wifi off; recorded phone clip as backup.
- Breath counter noisy: plain shirt, steady light, stable camera; recorded backup.
- Cost: ~$30-60 of the $200 Modal credit. Mac: M4 Pro, 24 GB RAM, ~16 GB disk free (Jason can free ~40 GB).

## Cut list if behind at 9 am Sat (cut in this order)
1. Voice input. 2. One Health notes. 3. Tool-call visuals + memory gauge. 4. Breath counter.
Never cut: the size ladder, the phone/offline triage, the flagged case, the cluster map.
