# Decisions and Jason's preferences (from the planning chat, 2026-12-04)

## What Jason wants
- Bio and EA biosecurity over healthcare ops. Pandemic prevention is a priority interest. Third-world impact
  ("stabilizing diseases in low-income countries") is the other pull.
- "Impressive demo + impressive problem is the best combo." The problem is already strong; the demo must be.
- The technically interesting part (big model to small) must be VISIBLE in the demo, not hidden.
- Text-only felt "lame": add a physical/visual modality where it carries meaning (phone, camera, map).
- Novelty matters: verify prior work before claiming anything is new; have the "X exists; ours adds Z" line.
- Solo build. He is the speaker and owns the demo; he trusts nobody else to present. He told Nico (teammate)
  at ~5 pm Fri; teams dissolved anyway. Confirm with an organizer that a solo submission is allowed.
- Wants to understand the system fully; explain plainly when asked.

## Ideas considered and why they were rejected or parked
| Idea | Verdict | Why |
|---|---|---|
| TB from chest X-ray | rejected | qXR, CAD4TB, Lunit deployed; WHO endorsed CAD in 2021 |
| TB cough audio | rejected | Google HeAR, Swaasa exist |
| TB adherence voice agent (ElevenLabs) | parked, liked | Khushi (India), Aida (KNCV), IVR trials exist; ours = outbound calls + side-effect triage. "Not bio enough." See hq/output/health-frontier/ideas.md |
| Anemia from eyelid/nail photo | rejected | AnemoCheck: 1.4M users (2025); gap is Hb < 10 |
| Malaria smear | rejected | NIH Malaria Screener on Play store, WHO level 3 |
| ctDNA recurrence (teammate) | rejected | Signatera not FDA approved (LDT); data proprietary/controlled access |
| AI bio evals, wastewater | rejected | "super saturated" per Jason |
| Sentinel siting optimizer, clean-air planner | rejected | not technically interesting / "lame" |
| Offline IMCI triage on phone | rebuilt | EaseHealth, SHIFA, PocketTriage, TriageMate exist; gap = phone RAM |
| Skin NTDs few-shot | backup | novel and bio, but image data scarce |
| Pneumonia specialist on a $60 phone | merged | it is the triage core of the chosen idea |

## Chosen
Frontier Sentinel (see context.md): distilled MedGemma 2 triage + out-of-protocol flag + cluster map,
demoed on an iPhone in airplane mode with a size ladder.

## Judge feedback (Fri 2026-12-04 ~7:45 pm, relayed by Jason)
- Sell to aid workers / NGOs, not consumers.
- Win on a benchmark of their actual task and pitch it like OpenEvidence or Hippocratic: "better at what you do."
- Data can upload continuously to the cloud; on-device is not required, which relaxes the phone constraint.
- Earlier tonight Jason rejected: note-in/decision-out text triage ("another chatbot"), RL unless it beats
  prompting, consumer framing. Problem lens: expected lives saved (EA), incl. spillover in Africa as pandemic tail risk.
  Verified problem list: `docs/problems.md`; funding neglect numbers: `docs/neglect-data.md`.

## Direction (Fri 2026-12-04 ~8:30 pm, Jason)
- Pandemic prevention beats pneumonia as the problem. Must be voice first.
- Worry: pandemic work tends to become voice/chat, which is not interesting. Jason floated an "ontology" (a
  structured graph of people, places, events, symptoms built from reports) as the interesting core.
- Native iPhone app confirmed. Agents on the Mac overnight are OK. English only. Watch Modal credits.

## Goal and benchmark-first (Fri 2026-12-04 ~9:55 pm, Jason)
- Real goal: raise awareness of biosecurity/pandemic prevention and win the hackathon. Not building a company.
- Measure before claiming: benchmark stock MedGemma 2 on African-accented medical speech and AfriMed-QA first;
  only then decide what to fine-tune. Real datasets beat synthetic for the pitch. Never tune on the test set.
- Open question from Jason: why would CHWs actually use it? Evidence so far: Senegal CHWs cite literacy
  barriers and ask for better reporting tools (WHO TDR, Oct 2025).
- How bad is detection really: WHO AFRO, 296 outbreaks 2017-19, median detection 8 days (IQR 2-28);
  7-1-7 study, 5 countries, 41 events: median 6 days, range 0-157, 54% met 7-day detection
  (https://pmc.ncbi.nlm.nih.gov/articles/PMC10156425/). The median is fine; the tail is the danger.
- Existing CHW reporting tools: CommCare, Community Health Toolkit, DHIS2 Tracker (GHSP 2023 review).
