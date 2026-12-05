# Frontier Sentinel: 3:00 Pitch Script

Target runtime: **2:50** (10 seconds of buffer before the 3:00 cutoff).
Speaking pace: calm, direct, ~140 words per minute. Short sentences. Pause on big numbers.
Every number traces to `pitch/facts.md` (or `results/*.json` once Modal runs finish).

---

## Beat 1 | 0:00 - 0:20 | Room Poll Results (Slide 1)
*[Show Slide 1: live poll results from Saturday morning breakfast.]*

"Before we started, we polled this room.
We asked how much NIH spends on cancer research versus pneumonia.
You guessed **[POLL_GUESS_RATIO]**.
We also asked how long Ebola spread in Guinea before anyone knew what it was.
You guessed **[POLL_GUESS_EBOLA]**."

*(~42 words, ~18s)*

---

## Beat 2 | 0:20 - 0:40 | The Real Numbers (Slide 2)
*[Advance to Slide 2: NIH FY2025 $7.85B vs $159M; Head et al. per-DALY bars.]*

"Here are the real numbers.
In 2025, NIH spent 7.85 billion dollars on cancer, and 159 million on pneumonia.
Nearly fifty to one.
Across G20 research funders, pneumonia gets 33 dollars per healthy year lost. Malaria gets 125. TB gets 156.
The diseases killing people in rural clinics barely register."

*(~54 words, ~20s)*

---

## Beat 3 | 0:40 - 1:00 | Personal Story (Slide 3)
*[Advance to Slide 3: Jason's story slot.]*

**[JASON PERSONAL STORY PLACEHOLDER - 15 seconds]**
*[Insert your real story here: seeing primary care in the US, then waiting months for a specialist referral.]*

*[Bridge line, ~5 seconds]:*
"That is the United States, with doctors and insurance.
Now picture a rural village where the first person to see you is a community health worker with a phone."

*(~28 words + ~35 words personal story, ~20s)*

---

## Beat 4 | 1:00 - 1:20 | Ebola Timeline and the 7-1-7 Tail (Slide 4)
*[Advance to Slide 4: 2014 Ebola timeline + 7-1-7 detection tail.]*

"Rural health and pandemic prevention are the same problem.
In December 2013, a toddler died in Meliandou, Guinea.
Four weeks later, the local health post alerted the district.
It still took twelve weeks to confirm Ebola.
In the 7-1-7 study across five countries, median detection was six days, but the tail stretched to 157 days.
The median is fine. Pandemics live in the tail."

*(~66 words, ~22s)*

---

## Beat 5 | 1:20 - 1:30 | Why Voice-First (Slide 5)
*[Advance to Slide 5: Senegal WHO TDR 2025 quote.]*

"Why do cases slip into that tail?
A 2025 WHO study in Senegal named literacy barriers and said health workers want better reporting tools.
So we built Frontier Sentinel: talk, do not fill out forms."

*(~35 words, ~12s)*

---

## Beat 6 | 1:30 - 2:10 | Live Demo: iPhone + Dashboard (Slide 6 -> Live Screen)
*[Advance to Slide 6 ("LIVE DEMO"), then switch to iPhone mirror + live dashboard on screen. Dashboard is pre-seeded at 4 linked cases ("WATCHING") in Meliandou.]*

*[Hold-to-talk on iPhone, speak synthetic Meliandou case report (~10s):]*
> "Child in Meliandou, two years old, fever for three days, vomiting, unable to drink. Malaria test is negative. Same household attended a funeral last week."

*[App plays spoken response from MedGemma 2 E4B and surfaces WHO follow-up questions + structured case card (~12s).]*

"It answers by voice and asks the exact WHO investigation follow-ups: anyone else sick at home, recent funerals, dead animals nearby.
No typing. No patient name, only a pseudonym.
And watch the district dashboard."

*[Point to dashboard: new record pulses onto Meliandou on the OSM map, links into the household/funeral graph, banner flips from amber WATCHING to red CLUSTER ALERT (~10s).]*

"Five linked unusual cases across two households in three weeks. The banner flips to Cluster Alert, before anyone has to guess the pathogen."

*(~60 words + ~15s live audio/dashboard action, ~40s)*

---

## Beat 7 | 2:10 - 2:30 | Benchmark: Stock vs Tuned MedGemma 2 (Slide 7)
*[Switch back to slides. Advance to Slide 7: Benchmark chart.]*

"To earn trust, the assistant has to beat stock models on African data.
MedGemma 2 launched two days ago, and its 4B model takes audio directly.
Nobody had tested it on African-accented medical speech.
We built a four-part held-out benchmark: AfriSpeech-Dialog, cleaned AfriMed-QA, IyawoBench from Nigeria, and WHO follow-up checklists.
**[INSERT REAL RESULTS LINE ONCE `results/*.json` LANDS: e.g., "Our LoRA-tuned model cut speech error from X% to Y% and raised triage accuracy from A% to B%."]**
Better at their job, measured."

*(~76 words, ~20s)*

---

## Beat 8 | 2:30 - 2:42 | Fits Real Workflows (Slide 8)
*[Advance to Slide 8: One case record -> Go.Data, DHIS2, FHIR.]*

"Every voice consult writes one structured case record.
Untouched by hand, it exports to the three systems ministries already run:
Go.Data for WHO contact tracing in 65 countries,
DHIS2 in 75-plus national health systems covering 40% of the world,
and HL7 FHIR R4, validated with zero errors.
Pseudonyms only. Transcripts never leave the device."

*(~56 words, ~14s)*

---

## Beat 9 | 2:42 - 2:55 | Two-Phase Plan and Ask (Slides 9 - 10)
*[Advance to Slide 9 (Phase 1 / Phase 2), then Slide 10 (Ask).]*

"Phase one is trust: a voice assistant aid workers actually want because it is better on their accents and their cases.
Phase two is surveillance: those same consults flow into Go.Data, DHIS2, and a live cluster graph.
We are looking for NGO field partners and global health reviewers to validate this with real health workers.
Thank you."

*(~57 words, ~15s)*

---

## Timing Summary
- 0:00 - 0:20: Poll results (20s)
- 0:20 - 0:40: Funding contrast (20s)
- 0:40 - 1:00: Personal story (20s)
- 1:00 - 1:20: Ebola timeline + 7-1-7 tail (20s)
- 1:20 - 1:30: Senegal CHW quote (10s)
- 1:30 - 2:10: Live iPhone + dashboard demo (40s)
- 2:10 - 2:30: Benchmark chart (20s)
- 2:30 - 2:42: Workflow export slide (12s)
- 2:42 - 2:55: Two-phase plan + Ask (13s)
- **Total target: ~2:55** (5s buffer before 3:00).

## Backup Plan
If Wi-Fi or the phone fails during Beat 6:
1. Run the single `curl` command from `dashboard/STATUS.md` to fire the live Meliandou cluster alert on the local dashboard, OR
2. Play the pre-recorded 30-second video clip of the iPhone + dashboard flow.
