# Frontier Sentinel: Verified Pitch Facts

External claims Jason may say on stage were checked against the cited primary sources on 2026-12-04 ET. Project benchmark scores are in the [results ledger](../results/ledger.json).
Items that could not be confirmed at the primary source, or that carry an important caveat, are explicitly flagged.

---

## 0. Poll Opener: What Killed the Most People in the 20th Century

### 0.1 Smallpox vs wars vs the 1918 flu
- **Claim:** Smallpox killed about 300 million people in the 20th century alone (WHO range 300 to 500 million). That is more than every war of the century combined (about 231 million, Leitenberg, a total that already includes war-caused famine and disease) and about 6x the 1918 H1N1 flu (about 50 million; estimates run 17 to 100 million).
- **Status:** Smallpox and war figures from secondary summaries of the primary sources (Henderson's review quoted by Our World in Data; Leitenberg 2006 UMD CISSM page). 1918 figure is CDC's standard estimate.
- **Caveat for stage:** Say "the deadliest single disease" and "more than every war of the century combined". Do NOT say it beat heart disease or cancer. About 4.13 billion people died of all causes in the 20th century ("The Deadly Century" table). Our rough estimate, not a published figure: heart disease averaged roughly 15% of deaths over the century (about 30% by 2000), so about 600M, clearly more than smallpox; cancer averaged roughly 5 to 7%, so about 200 to 300M, too close to call. They are categories of many diseases, while smallpox is one virus, which is why "single disease" is the honest claim. Lower war tallies (Matthew White, 64M) only widen the war gap.
- **URLs:** https://ourworldindata.org/smallpox ; https://cissm.umd.edu/node/5821 ; https://www.cdc.gov/flu/pandemic-resources/1918-pandemic-h1n1.html
- **Date read:** 2026-12-05 ET

### 0.2 Smallpox did it in 77 years, with a vaccine already 100 years old
- **Claim:** Jenner's vaccine dates from 1796, yet smallpox still killed about 2 million people in 1967, when WHO's intensified eradication program began (10 to 15 million cases that year, only 132,000 reported). Last natural case 1977 (Somalia); declared eradicated May 1980. So its ~300M deaths came in about 77 years: roughly 4M a year, ahead of cancer for most of the century (cancer reached ~7M a year only by 2000).
- **Status:** 2M (1967) is WHO's final eradication report as quoted by Our World in Data. Per-year figure is our arithmetic (300M / 77 years).
- **URL:** https://ourworldindata.org/smallpox-is-the-only-human-disease-to-be-eradicated-heres-how-the-world-achieved-it
- **Date read:** 2026-12-05 ET

### 0.3 Smallpox vs flu vs H5N1 (motivation, published figures only)
- **Claim:** Smallpox R0 was about 3.5 to 6 in historical outbreaks (Gani and Leach, Nature 2001: 4.3 Boston 1721, 3.4 Burford 1758). The 1918 flu's R0 was about 2 to 3 (Mills, Robins and Lipsitch, Nature 2004), yet it killed about 50M in two years. H5N1 avian flu has killed 477 of 993 known human cases since 2003 (48%, WHO to 19 Dec 2025), but it has no sustained human-to-human spread, so it has no human R0 at all. Egypt reported more human H5N1 cases than any country but Indonesia (about 359 cases, 120 deaths: NEEDS CHECK against WHO cumulative table).
- **Stage line:** "H5N1 kills about half the people it infects. It just can't spread between people yet. If that changes, the first person to see it will be a health worker with a cheap phone."
- **Scope:** Quote only published figures. Do not speculate on what would make H5N1 transmissible or model its spread (project guardrail).
- **URLs:** https://www.nature.com/articles/414748a ; https://cdn.who.int/media/docs/default-source/influenza/h5n1-human-case-cumulative-table/2026_table_h5n1_march.pdf
- **Date read:** 2026-12-05 ET

## 1. Funding Neglect Contrast

### 1.1 NIH RCDC Categorical Spending (FY2023 to FY2025)
- **Claim:** In FY2025, NIH spent $7,853M ($7.85B) on Cancer vs $159M on Pneumonia (~49x more on cancer than pneumonia, and ~4.6x more on Pediatric Cancer alone at $732M). NIH also spent $218M on Malaria, $588M on Tuberculosis, $3,379M on Emerging Infectious Diseases, and $2,628M on Biodefense and Related Countermeasures.
- **Status:** VERIFIED (live table read via headless browser from NIH RePORT).
- **Verbatim quote:**
  - Table header: `"Research/Disease Areas (Dollars in millions and rounded)"`, `"Table Published: June 23, 2026"`
  - Table rows (FY2023 / FY2024 / FY2025, $ millions):
    - `Cancer`: `7968 (7774)` / `8050 (7852)` / `7853`
    - `Pediatric Cancer`: `714` / `729` / `732`
    - `Pneumonia`: `161` / `158` / `159`
    - `Malaria`: `244` / `242` / `218`
    - `Tuberculosis`: `595` / `578` / `588`
    - `Emerging Infectious Diseases`: `4025` / `3691` / `3379`
    - `Biodefense and Related Countermeasures`: `3093` / `2884` / `2628`
  - Methodology caveat on page: `"The research categories are not mutually exclusive. Individual research projects can be included in multiple categories so amounts depicted within each column of this table do not add up to 100 percent of NIH-funded research."`
- **Caveat for stage:** NIH is US-focused, so this is a priorities contrast from one funder using one consistent methodology, not a global total.
- **URL:** https://report.nih.gov/funding/categorical-spending
- **Date read:** 2026-12-04 ET

### 1.2 G20 Infectious Disease Research Funding per DALY (Head et al., Lancet Global Health 2020)
- **Claim:** Across G20 public and philanthropic funders (2000 to 2017, $104.9B across 94,074 awards), research funding per 2017 DALY was $33 for pneumonia ($3.5B total), $125 for malaria ($5.6B), $156 for tuberculosis ($7.0B), and $772 for HIV/AIDS ($42.1B). Funding correlates only weakly with disease burden (Spearman r = 0.30) and is often reactive after outbreaks.
- **Status:** VERIFIED (primary paper read directly on PMC).
- **Verbatim quote:**
  > "The final 2000-17 dataset included 94 074 awards for infectious disease research, with a sum investment of $104.9 billion (annual range 4.1 billion to 8.4 billion) [...] HIV/AIDS received $42.1 billion (40.1%), tuberculosis received $7.0 billion (6.7%), malaria received $5.6 billion (5.3%), and pneumonia received $3.5 billion (3.3%)."
  > "Based on funding per 2017 disability-adjusted life years (DALYs), HIV/AIDS received the greatest relative investment ($772 per DALY), compared with tuberculosis ($156 per DALY), malaria ($125 per DALY), and pneumonia ($33 per DALY)."
  > "We observed weak positive correlation (r=0.30) between investment and 2017 disease burden."
  > "Investments for high-threat pathogens (eg, Ebola virus and coronavirus) were often reactive and followed outbreaks. We found little evidence that funding is proactively guided by global burden or pandemic risk."
- **Citation:** Head MG, Brown RJ, Newell M-L, Scott JAG, Batchelor J, Atun R. *The Lancet Global Health*. 2020;8(10):e1295-e1304. doi:10.1016/S2214-109X(20)30357-0.
- **URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC7505652/
- **Date read:** 2026-12-04 ET

### 1.3 Global Under-5 Child Deaths (UNICEF / UN IGME 2024 Estimates)
- **Claim:** 4.9 million children under five died in 2024, including 2.3 million newborns ("nearly half"). Sub-Saharan Africa accounted for 58% of all under-five deaths. After the first month, malaria was the single largest killer (17%), with diarrhoea and pneumonia named as major killers.
- **Status:** VERIFIED (primary UNICEF press release read directly; full UN IGME PDF not fetched).
- **Verbatim quote:**
  > "An estimated 4.9 million children died before their fifth birthday in 2024, including 2.3 million newborns, according to new estimates released today. Most of these deaths are preventable with proven, low-cost interventions and access to quality health care."
  > "Newborn deaths account for nearly half of all under-five deaths, reflecting slower progress in preventing deaths around the time of birth. Leading causes among newborns were complications from preterm birth (36 per cent) and complications during labour and delivery (21 per cent)."
  > "Beyond the first month, infectious diseases such as malaria, diarrhoea, and pneumonia were major killers. Malaria remained the single largest killer in this age group (17 per cent)"
  > "In 2024, sub-Saharan Africa accounted for 58 per cent of all under-five deaths. In the region, the nine leading infectious diseases were responsible for 54 per cent of all under-five deaths."
- **Caveat for stage:** Do NOT say "pneumonia is the #1 killer of children"; UNICEF's 2024 release names malaria as the single largest post-neonatal killer (17%) and lists pneumonia and diarrhoea as major killers without separate percentages.
- **URL:** https://www.unicef.org/press-releases/progress-reducing-child-deaths-slows-49-million-children-under-five-die-2024
- **Date read:** 2026-12-04 ET

### 1.4 Lower Respiratory Infection Deaths (GBD 2021)
- **Claim:** Lower respiratory infections caused 2.18 million deaths globally in 2021 (all ages).
- **Status:** VERIFIED (via GBD 2021 analysis in *Viruses* 2025, PMC12299902; note PMC11126520 is the broader GBD 2021 288-causes paper whose exact LRI table row was truncated in HTML preview, so PMC12299902 is cited directly for the exact 2,183,001 count).
- **Verbatim quote:**
  > "At the global level, the number of deaths due to LRIs decreased from 2,976,802 (95% UI: 2,710,043-3,242,877) in 1991 to 2,183,001 (95% UI: 1,979,915 to 2,360,084) in 2021, a decrease of 26.67%."
- **URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC12299902/ (GBD 2021 causes parent paper: https://pmc.ncbi.nlm.nih.gov/articles/PMC11126520/)
- **Date read:** 2026-12-04 ET

---

## 2. Outbreak Detection: Ebola 2014 Timeline and 7-1-7 Tail Risk

### 2.1 2014 West Africa Ebola Outbreak Detection Timeline (WHO)
- **Claim:** The index child in Meliandou, Guinea fell ill on 26 Dec 2013 and died 2 days later. On 24 Jan 2014 (~4 weeks in), the head of the Meliandou health post alerted district officials to five rapidly fatal cases. The Ministry of Health issued its first alert on 13 Mar 2014. Institut Pasteur confirmed a filovirus on 21 Mar 2014 (~12 weeks after onset) and Zaire ebolavirus on 22 Mar 2014. WHO was notified on 22 Mar and publicly announced the outbreak on 23 Mar 2014.
- **Status:** VERIFIED (both WHO primary pages read directly).
- **Verbatim quotes:**
  - From WHO "Origins of the Ebola epidemic" (Jan 2015):
    > "A 'mysterious' disease began silently spreading in a small village in Guinea on 26 December 2013 but was not identified as Ebola until 21 March 2014."
    > "The remote and sparsely populated village of Meliandou, with only 31 households, is located in Gueckedou District in what is known as the Forest Region."
    > "The first alert was raised on 24 January, when the head of the Meliandou health post informed district health officials of five cases of severe diarrhoea with a rapidly fatal outcome."
    > "The Ministry of Health issued its first alert to the unidentified disease on 13 March 2014."
    > "On 21 March, the Institut Pasteur in Lyon, France, a WHO Collaborating Centre, confirmed that the causative agent was a filovirus, narrowing the diagnosis down to either Ebola virus disease or Marburg haemorrhagic fever."
    > "The next day, the laboratory confirmed that the causative agent was the Zaire species, the most lethal virus in the Ebola family. That same day, the government alerted WHO to what was described as a 'rapidly evolving' outbreak of Ebola virus disease."
  - From WHO "Ground zero in Guinea" (Sep 2015):
    > "On 26 December 2013, a 2-year-old boy in the remote Guinean village of Meliandou fell ill with a mysterious illness characterized by fever, black stools, and vomiting. He died 2 days later."
- **Minor nuance:** The Jan 2015 WHO report calls the index child "an 18-month-old boy"; the Sep 2015 WHO report calls him "a 2-year-old boy". Say "a toddler" or "the index child" to avoid the minor age discrepancy. Also note WHO notification date: the Jan 2015 page states the government alerted WHO on 22 March (WHO publicly announced the outbreak on 23 March).
- **URLs:**
  - https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic
  - https://www.who.int/news/item/04-09-2015-ground-zero-in-guinea-the-ebola-outbreak-smoulders-undetected-for-more-than-3-months
- **Date read:** 2026-12-04 ET

### 2.2 7-1-7 Outbreak Timeliness Study (Five Countries, 41 Events)
- **Claim:** Across 41 public health events in five countries (Brazil, Ethiopia, Liberia, Nigeria, Uganda; 2018 to 2022), 54% (22/41) met the 7-day detection target. Median detection was 6 days, but the tail stretched to 157 days. 61% (25/41) of detection bottlenecks occurred at the health facility level. Only 27% (11/41) met the complete 7-1-7 target.
- **Status:** VERIFIED (primary paper read directly on PMC).
- **Verbatim quote:**
  > "In this retrospective, observational study, we conducted reviews of public health events in Brazil, Ethiopia, Liberia, Nigeria, and Uganda with staff from ministries of health and national public health institutes. For selected public health events occurring from Jan 1, 2018, to Dec 31, 2022, we calculated timeliness intervals for detection, notification, and early response actions"
  > "Of 41 public health events assessed, 22 (54%) met a target of 7 days to detect (median 6 days [range 0-157]), 29 (71%) met a target of 1 day to notify (0 days [0-24]), and 20 (49%) met a target of 7 days to complete all early response actions (8 days [0-72]). 11 (27%) events met the complete 7-1-7 target, with variation among event types. 25 (61%) of 41 bottlenecks to and 27 (51%) of 53 enablers of detection were at the health facility level"
- **Citation:** Bochner AF, Makumbi I, Aderinola O, et al. *The Lancet Global Health*. 2023;11(6):e871-e879. PMCID: PMC10156425.
- **URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC10156425/
- **Date read:** 2026-12-04 ET

---

### 2.3 Outbreaks reported in Africa per year (Africa CDC, Jan 2025)
- **Claim:** Africa CDC's Director General reported 213 public health events (outbreaks) on the continent in 2024, up from 166 in 2023 (about 4 a week). A joint Africa CDC/WHO briefing summary (BlueDot) gives 242 for 2024; counting rules differ, so say "over 200".
- **Source:** news report of the Africa CDC briefing (Xinhua via The Star, 18 Jan 2025): https://www.thestar.com.my/news/world/2025/01/18/africa-reports-over-200-disease-outbreaks-in-2024 . Not read at an Africa CDC primary page.
- **Codex stat check (2026-12-05):** "46% miss the 7-day detection target" = 19/41 in 2.2 (fine). "61% of bottlenecks at community or facility level": the source says health facility level only. "~29% of routine reports late" has no source here: do not use.

### 2.4 Uganda 2022 Sudan ebolavirus (recent detection-delay example)
- **Claim:** Case onsets ran 8 Aug to 27 Nov 2022; the index case tested positive 19 Sep and the outbreak was declared 20 Sep (~6 weeks after the first known case). Community deaths from Ebola-like illness went back to August. 164 cases (142 confirmed, 22 probable), 77 deaths (deaths figure from Claude's recall of WHO's end-of-outbreak count: CHECK). 60% (26/43) of early case-patients first sought care at private facilities.
- **Sources:** WHO DON410 https://www.who.int/emergencies/disease-outbreak-news/item/2022-DON410 ; Lancet Glob Health 2024 descriptive study https://pmc.ncbi.nlm.nih.gov/articles/PMC11413514 ; BMC Infect Dis 2024 IDSR gaps https://bmcinfectdis.biomedcentral.com/articles/10.1186/s12879-024-09659-5 (via web search summaries, 2026-12-05).

## 3. Why Community Health Workers Need Voice-First Tools

### 3.1 Senegal Community-Based Surveillance Study (WHO TDR, Oct 2025)
- **Claim:** In a July 2025 WHO TDR mixed-methods study in Agnam Civol, Matam Region, Senegal (18 CHWs plus district, regional, and ministry officials), CHWs faced literacy barriers and limited training, and explicitly asked for better reporting tools and broader disease coverage.
- **Status:** VERIFIED (primary WHO TDR news release read directly).
- **Verbatim quotes:**
  > "Eighteen CHWs, alongside health officials from the district, region and Ministry of Health and Social Action were interviewed."
  > "Despite its success, the community-based surveillance model faces challenges such as limited training for CHWs, literacy barriers and financial constraints affecting access to care. CHWs also reported the need for broader disease coverage, better reporting tools and stronger logistical support."
- **Caveat for stage:** The article does not specify whether "literacy barriers" refers to CHWs, community members, or both. Safe phrasing: "A 2025 WHO study of community surveillance in Senegal named literacy barriers as a challenge, and health workers asked for better reporting tools."
- **URL:** https://tdr.who.int/newsroom/news/item/13-10-2025-supporting-maternal-and-child-health-and-early-detection-of-epidemics-in-senegal
- **Date read:** 2026-12-04 ET

---

## 4. Existing Health Systems (Workflow Integration)

### 4.1 DHIS2 Country Count and Population Reach
- **Claim:** DHIS2 is the world's largest Health Information Management System (HMIS), used by ministries of health in 80 LMICs (and 90+ countries in the Global South across HISP UiO's count, with 75 using it at national scale; 100+ countries including NGO programs), covering 3.2 billion people (40% of the world's population).
- **Status:** VERIFIED (two primary DHIS2.org pages read directly).
- **Verbatim quotes:**
  - From `dhis2.org/in-action/`:
    > "Today, DHIS2 is the world's largest Health Information Management System (HMIS) platform, in use by ministries of health in 80 low and middle-income countries. 3.2 billion people (40% of the world's population) live in countries where DHIS2 is used. With the inclusion of NGO-based programs, DHIS2 is in use in more than 100 countries."
  - From `dhis2.org/invest-in-routine-systems/`:
    > "used by ministries of health in more than 90 countries in the global south as an integrated health information system (HIS), with 75 of these countries using DHIS2 at national scale."
- **Safe stage line:** "DHIS2 is used nationally in 75 countries. Countries where it is used are home to 40% of the world's population."
- **URLs:**
  - https://dhis2.org/in-action/
  - https://dhis2.org/invest-in-routine-systems/
- **Date read:** 2026-12-04 ET

### 4.2 WHO Go.Data Deployments
- **Claim:** Go.Data is WHO and GOARN's outbreak investigation and contact-tracing platform, launched in 2019 (first deployed for diphtheria in Cox's Bazar, Bangladesh, and Ebola in DRC and Uganda). During 2020 to 2021, WHO and GOARN supported Go.Data projects in 65 countries or territories and over 115 institutions. Go.Data became open-source in April 2024.
- **Status:** VERIFIED (primary WHO Go.Data portal, WHO 2021 Annual Report page, and WHO feature story read directly).
- **Verbatim quotes:**
  - From WHO Go.Data Annual Report 2021 (`who.int/publications/i/item/9789240043893`):
    > "During 2020-2021, WHO and GOARN partners provided support to Go.Data projects in 65 countries or territories and over 115 institutions, in which implementation is conducted at national, subnational or institutional levels."
  - From WHO Go.Data portal (`who.int/tools/godata`):
    > "Recognizing its success and growing demand, Go.Data transitioned to an open-source solution in April 2024, allowing countries and institutions to further tailor it to their local contexts."
  - From WHO feature story (`who.int/news-room/feature-stories/detail/who-launched-a-tool-to-track-outbreaks-in-real-time-in-2019-then-came-covid-19`):
    > "Go.Data was first used in 2019 in response to an outbreak of diphtheria among refugees in Cox's Bazar, Bangladesh and Ebola in the Democratic Republic of the Congo and Uganda."
- **URLs:**
  - https://www.who.int/tools/godata
  - https://www.who.int/publications/i/item/9789240043893
  - https://www.who.int/news-room/feature-stories/detail/who-launched-a-tool-to-track-outbreaks-in-real-time-in-2019-then-came-covid-19
- **Date read:** 2026-12-04 ET

### 4.3 HL7 FHIR R4 Validation (Frontier Sentinel Exporters)
- **Claim:** Frontier Sentinel exports the same structured case record to Go.Data, DHIS2 Tracker, and HL7 FHIR R4 (4.0.1) transaction bundles. All 20 synthetic sample bundles pass the official HL7 FHIR validator with 0 errors (88 expected warnings for unpublished local code systems and offline terminology mode), with pseudonyms only (`PSEUDED` security tag) and transcripts excluded.
- **Status:** VERIFIED (from `exporters/STATUS.md` and `exporters/samples/` in this repo).
- **Source:** `exporters/STATUS.md` (`bundles: 20  errors: 0  warnings: 88`).
- **Date read:** 2026-12-04 ET

---

## 5. Model and Benchmark Sources

### 5.1 MedGemma 2 (E4B) Model Card
- **Claim:** Google released MedGemma 2 on Dec 3, 2026 (built on Gemma 4). The 4B variant (`google/medgemma-2-E4B-it`) is the only MedGemma 2 checkpoint that accepts native audio input (~300M audio encoder parameters, 16 kHz, 30s max duration; 26B MoE has text and vision only). On the model card, MedGemma 2 4B scores 68.3% accuracy on AfriMed-QA (vs 66.9% for Gemma 4 E4B). Audio evaluations on the model card cover de-identified medical dictation (WER 7.3% to 17.6% across five dictation datasets), not African-accented speech.
- **Status:** VERIFIED (model card read directly on Hugging Face).
- **Verbatim quotes:**
  - Release date: `"Dec 3, 2026: Initial release"`
  - Modalities table:
    - `Input modalities | MedGemma 2 4B (E4B): Text, vision (images, volumes, video), and audio. | MedGemma 2 26B MoE (A4B): Text and vision (images, volumes, video).`
    - `Audio Encoder Parameters | ~300M | N/A`
  - Audio spec: `"Audio (4B only) - 16 kHz sampling and 30s max duration"` (note: source uses an em dash between `(4B only)` and `16 kHz`; replaced here with hyphen to comply with repo no-em-dash rule).
  - Post-training data: `"Post-training uses a diverse set of de-identified and licensed medical data, including medical text, medical question-answer pairs, FHIR-based EHR data, 2D and 3D radiology images, histopathology images, ophthalmology images, dermatology images, medical documents, and (for the 4B model) medical audio."`
  - AfriMed-QA score: `"AfriMed-QA | Accuracy | 68.3 | - | 66.9"` (MedGemma 2 4B = 68.3, Gemma 4 E4B = 66.9).
  - Audio evals: `"Medical speech transcription for MedGemma 2 4B (the only MedGemma 2 variant with audio input support) was evaluated on de-identified medical dictation, with Gemma 4 E4B and MedASR shown for comparison."`
  - Dictation WER table (MedGemma 2 4B): Radiology dictation 10.6%, family medicine 11.9%, general and internal medicine 15.9%, internal medicine 17.6%, Eye Gaze chest X-ray dictation 7.3%.
  - Fine-tuning expectation: `"Developers are expected to fine-tune MedGemma for improved performance on their use case."`
- **Caveat for stage:** The card does not list individual post-training datasets, so we cannot rule AfriSpeech in or out of training. Do not claim contamination or non-contamination for AfriSpeech; state simply that African-accented medical speech is not evaluated on the card.
- **URL:** https://huggingface.co/google/medgemma-2-E4B-it
- **Date read:** 2026-12-04 ET

### 5.2 AfriMed-QA v2 Citation
- **Claim:** AfriMed-QA is a pan-African, multi-specialty English medical QA benchmark with 15,275 questions (v2 release; 3,910 expert MCQs, 359 expert SAQs, 11,006 crowdsourced items) sourced from 60+ medical schools across 16 countries covering 32+ medical specialties. Published at ACL 2025 (Long Papers, pp. 1948-1973; Best Social Impact Award).
- **Status:** VERIFIED (primary arXiv abstract and Hugging Face dataset card read directly).
- **Verbatim quotes:**
  - From arXiv:2411.15640:
    > "we introduce AfriMed-QA, the first large-scale Pan-African English multi-specialty medical Question-Answering (QA) dataset, 15,000 questions (open and closed-ended) sourced from over 60 medical schools across 16 countries, covering 32 medical specialties."
  - From Hugging Face `intronhealth/afrimedqa_v2`:
    > "Number of Questions: 15,275" / "Total Number of Unique Contributors: 621" / "Medical Schools: 60+" / "AfriMed-QA-Expert-MCQ: 3,910"
- **Citation:** Olatunji T, Nimo C, Owodunni A, et al. *AfriMed-QA: A Pan-African, Multi-Specialty, Medical Question-Answering Benchmark Dataset*. Proceedings of ACL 2025 (Volume 1: Long Papers), pp. 1948-1973. doi:10.18653/v1/2025.acl-long.96. arXiv:2411.15640.
- **URLs:**
  - https://arxiv.org/abs/2411.15640
  - https://huggingface.co/datasets/intronhealth/afrimedqa_v2
- **Date read:** 2026-12-04 ET

### 5.3 AfriSpeech-Dialog Citation
- **Claim:** AfriSpeech-Dialog is a benchmark dataset of 50 simulated medical and non-medical African-accented English conversations (~6 hours total; 20 medical dialogues ~2 hours in the medical subset) designed to evaluate ASR and speaker diarization; SOTA ASR systems show a 10%+ performance degradation compared with native accents.
- **Status:** VERIFIED (primary arXiv abstract and Hugging Face dataset card read directly).
- **Verbatim quotes:**
  - From arXiv:2502.03945:
    > "We introduce Afrispeech-Dialog, a benchmark dataset of 50 simulated medical and non-medical African-accented English conversations, designed to evaluate automatic speech recognition (ASR) and related technologies. We assess state-of-the-art (SOTA) speaker diarization and ASR systems on long-form, accented speech, comparing their performance with native accents and discover a 10%+ performance degradation."
  - From Hugging Face `intronhealth/afrispeech-dialog`:
    > "AfriSpeech-Dialog is a pan-African conversational speech dataset with 6 hours of recorded dialogue, designed to support speech recognition (ASR) and speaker diarization applications."
- **Citation:** Sanni M, Abdullahi T, Kayande DD, et al. (including Olatunji T). *Afrispeech-Dialog: A Benchmark Dataset for Spontaneous English Conversations in Healthcare and Beyond*. arXiv:2502.03945 (2025).
- **URLs:**
  - https://arxiv.org/abs/2502.03945
  - https://huggingface.co/datasets/intronhealth/afrispeech-dialog
- **Date read:** 2026-12-04 ET

### 5.4 IyawoBench v1.0 Citation
- **Claim:** IyawoBench v1.0 (May 22, 2026; arXiv:2605.23465) is a benchmark of 200 synthetic clinical vignettes across 8 febrile illness categories derived from statistical distributions of 1,200 real patient encounters at 19 primary health centres in Oyo State, Nigeria. Evaluates structured triage accuracy (`REFER NOW`, `REFER TODAY`, `TREAT HERE`) and critical safety score.
- **Status:** VERIFIED (primary arXiv abstract read directly).
- **Verbatim quote:**
  > "We introduce IyawoBench v1.0, a dataset of 200 synthetic clinical vignettes across eight febrile illness categories derived from statistical distributions of 1,200 real patient encounters at 19 primary health centres (PHCs) in Oyo State, Nigeria. Six LLMs were evaluated on structured triage classification across two metrics: triage accuracy and safety score."
  > "All six models achieved 100% safety scores (95% CI: 96.4-100.0%), never downgrading a critical REFER NOW case to TREAT HERE. Triage accuracy varied substantially: Claude Sonnet (claude-sonnet-4-5) 67.5% (95% CI: 60.8-73.7%), Llama 4 Scout 59.5% (52.5-66.2%), Llama 3.3 70B 43.0% (36.2-50.0%), and Llama 3.1 8B 39.0% (32.4-45.9%)."
- **Citation:** Gabriel AO, Olawuyi DA, Ajayi O, Aderemi T. *IyawoBench: A Benchmark for Evaluating Large Language Model Clinical Triage Accuracy on Undifferentiated Febrile Illness in Nigerian Primary Health Settings*. arXiv:2605.23465 (May 22, 2026).
- **URL:** https://arxiv.org/abs/2605.23465
- **Date read:** 2026-12-04 ET

### 5.5 Held-out AfriSpeech Results
- **Claim:** On 1,000 held-out AfriSpeech clinical clips, medical-word recall was 89.93% for stock Whisper, 91.68% for AfriSpeech-tuned Whisper, and 94.29% for Sentinel (stock Whisper with our trained MedGemma fixer). These speech scores do not measure triage accuracy.
- **Source:** `test_set_1000.what` and `head_to_head_scorer_v2.medical_word_recall_pct` in the results ledger.

---

## 6. Unverified / Flagged Items (Do Not Cite Without Verification)

- **G-FINDER 2023 absolute dollar totals for pneumonia and diarrhoea:** Full report PDF returned 403 in earlier checks and was not re-verified here. Do not cite absolute G-FINDER dollar figures for pneumonia/diarrhoea on stage.
- **WHO AFRO 2017-2019 296 outbreaks (median 8 days, IQR 2-28):** Mentioned in `docs/decisions.md` without a direct URL; not re-verified at the primary source in this pass. Use the verified 7-1-7 study (median 6 days, range 0-157, 54% within 7 days, PMC10156425) on stage instead.
