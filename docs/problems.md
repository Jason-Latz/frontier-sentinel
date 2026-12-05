# Problems, ranked for expected lives saved (checked 2026-12-04 ~7:30 pm ET)

Each problem: a cheap fix already exists, and people still die because something goes unseen or unmeasured.
Every number has a source. Novelty anchor: MedGemma 2 (2026-12-03); its E4B phone model takes text, images,
video and audio on device (audio only in E4B). https://huggingface.co/google/medgemma-2-E4B-it

## 1. Fast breathing is miscounted, so pneumonia goes untreated (or is overtreated)
- Scale: lower respiratory infections 2.18M deaths/yr, all ages (GBD 2021, https://pmc.ncbi.nlm.nih.gov/articles/PMC11126520).
- Fix exists: amoxicillin. Diagnosis = count breaths for 60 s against an age cutoff.
- Bottleneck: Zambia, 537 filmed CHW visits vs experts: 81% agreement; 27% of truly fast-breathing children got
  no antibiotic, 20% of normal ones got one; counts within 2 breaths only 46% of the time
  (Sinyangwe 2016, https://pmc.ncbi.nlm.nih.gov/articles/PMC4806924/). Meta-analysis of 16 studies: pooled
  sensitivity 78%, specificity 86% (Khan 2022, https://pmc.ncbi.nlm.nih.gov/articles/PMC9037577/).
  23% of the Zambia videos were unusable (crying, moving children): the hard case is a squirming toddler.
- Neglect: NIH FY2025 pneumonia $159M vs cancer $7,853M; G20 research $33 per DALY vs malaria $125.
- Prior work: four counting aids tested in the UNICEF ARIDA trial; RGB and RGB-D breathing research exists, incl.
  pediatric RGB-D distress detection (2025) and an RGB vs time-of-flight comparison (arXiv 2611.34599).

## 2. Low blood oxygen is invisible without a pulse oximeter
- Lancet Global Health Oxygen Commission (Feb 2025): 374M people need medical oxygen a year; in LMICs fewer than
  1 in 3 who need it get it; pulse oximetry done for 19% at general hospitals, almost never in primary care.
  https://pmc.ncbi.nlm.nih.gov/articles/PMC11865010/
- No single hypoxaemia death total in the report.

## 3. Newborns: half of child deaths, in the first month
- 2.3M of 4.9M under-5 deaths (2024); preterm 36%, labour/delivery 21% of newborn deaths (UNICEF/UN IGME).
- Serious bacterial infection: about 1 in 5 newborn deaths (WHO). CHWs are trained to check newborn danger
  signs at home visits; no study found quantifying how often they miss them.
- Prior work: Wadhwani AI newborn anthropometry from phone video.

## 4. Bleeding after birth is underestimated
- Postpartum haemorrhage: 27% of maternal deaths (WHO); deaths estimated ~44k to ~70k/yr (sources conflict).
- Visual estimation misses about half of PPH (Lancet series 2026, via Oxford summary). The E-MOTIVE drape that
  measures blood cut severe bleeding 60% (WHO 2023).
  https://www.who.int/news/item/09-05-2023-lifesaving-solution-dramatically-reduces-severe-bleeding-after-childbirth

## 5. Spillover in Africa is caught late (the pandemic tail risk)
- WHO AFRO: zoonotic outbreaks up 63% in 2012-2022 vs 2001-2011; ~70% are Ebola and other haemorrhagic fevers.
  https://www.afro.who.int/pt/node/16427
- Ebola 2014: index case Dec 2013, identified Mar 2014. Containment is hardest where health systems are thinnest,
  which is why the catastrophic-pandemic case runs through here.
- No verified figure found for median time-to-detection in Africa.

## Ebola 2014 timeline (WHO, checked Fri 9:40 pm): the signal existed early; linking and testing were slow
- 26 Dec 2013: index child falls ill in Meliandou, dies two days later.
- 24 Jan 2014: head of the Meliandou health post alerts district officials: five cases of severe diarrhoea,
  rapidly fatal (about 4 weeks in).
- 13 Mar: Ministry of Health's first alert about an unidentified disease.
- 21-22 Mar: Institut Pasteur confirms filovirus, then Zaire ebolavirus. 23 Mar: WHO notification.
  https://www.who.int/news/item/04-09-2015-ground-zero-in-guinea-the-ebola-outbreak-smoulders-undetected-for-more-than-3-months
  https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic
- DHIS2: national HMIS in 75+ LMICs, ~40% of world population (DHIS2's own figure, https://dhis2.org/invest-in-routine-systems/).
- Modal credits: redeemed to workspace jason-latz (Modal email, Fri). This Mac still needs `modal setup`.

## Connectivity (verified in GSMA PDFs, Fri 2026-12-04 ~11:55 pm ET)
- 2025 edition (2024 data), Overview p.12: "Sub-Saharan Africa remains the region with the lowest mobile internet usage, with only 25% of the population using it and the largest coverage gap at 10%."
  https://www.gsma.com/somic/wp-content/uploads/2025/09/The-State-of-Mobile-Internet-Connectivity-2025-Overview-Report.pdf
- 2026 edition, p.16: SSA "has both the largest usage gap and largest coverage gap, at 66% and 9% respectively."
  https://www.gsma.com/somic/wp-content/uploads/2026/09/The-State-of-Mobile-Internet-Connectivity-2026.pdf
- Slide-safe line: "About 1 in 10 people in sub-Saharan Africa live with no mobile internet coverage at all (GSMA 2026: 9%)."
- NOT verified, do not say: any coverage figure for Meliandou or Gueckedou in 2013-14 (no primary source exists); a rural vs urban SSA split; Guinea national 4G coverage (only a secondary 78% figure).
