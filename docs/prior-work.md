# Prior work (checked 2026-12-04; cite in the pitch)

Line for judges: "Offline triage models exist (EaseHealth, SHIFA, PocketTriage) and need 4B+ models that most
CHW phones cannot run; surveillance tools read news or notes (HealthMap, EpiCast). Ours distills MedGemma 2,
released two days ago, ~100x smaller and adds on-device out-of-protocol detection feeding cluster alerts."

- MedGemma 2 (Google, 2026-12-03): 26B MoE + E4B phone model, tool calling.
  https://www.marktechpost.com/2026/12/04/google-medgemma-2-open-medical-model/
  https://pasqualepillitteri.it/en/news/38916/google-medgemma-2-open-medical-model-phone-offline
- EaseHealth, Crane AI Labs, Uganda: fine-tuned MedGemma 4B offline; 268 health workers, 15 facilities; main
  barrier: phones lack RAM. https://developers.google.com/health-ai-developer-foundations/showcase/crane-ai
- SHIFA (Gemma 4 E2B, IMCI guardrails, offline sync): https://github.com/Mist-Labs/shifa
- PocketTriage (Gemma 4, IMCI, airplane mode): https://yonkoo11.github.io/pockettriage/
- VoiceBridge (Gemma 4 E4B, WHO ETAT, llama.cpp): https://huggingface.co/OminousDude/voicebridge-gemma4
- MedGemma Impact Challenge winners incl. EpiCast (CHW observations to surveillance signals):
  https://blog.google/innovation-and-ai/technology/health/med-gemma-impact-challenge/?authuser=4
- CHW syndromic surveillance, Kenya (1.6M data points): https://link.springer.com/article/10.1007/s44250-023-00063-5
- Triage-model compression without retraining hurts accuracy (Dec 2026): https://arxiv.org/pdf/2612.04455
- 80,000 Hours pandemic priorities (early warning, PPE, far-UVC, DNA screening):
  https://80000hours.org/career-reviews/pandemic-prevention-biosecurity/
- Global mapping: 38 AI systems for CHWs, only 34% scaled past pilot:
  https://www.ictworks.org/what-are-generative-ai-solutions-for-community-health-workers/
