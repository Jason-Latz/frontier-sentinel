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
