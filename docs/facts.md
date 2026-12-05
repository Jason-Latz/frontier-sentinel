# Sentinel pitch fact sheet

## African-accented speech recognition

- **AfriSpeech-200:** About 200 hours of English speech, 67,577 clips, 2,463 speakers, 120 accents, and 13 countries. [Olatunji et al., dataset paper, abstract](https://aclanthology.org/2023.tacl-1.93/): “200hrs of Pan-African English speech, 67,577 clips from 2,463 unique speakers across 120 indigenous accents from 13 countries for clinical and general domain ASR”.
- **Dataset license:** Noncommercial, attribution, share alike. [Dataset paper, footnote 2](https://aclanthology.org/2023.tacl-1.93.pdf#page=2): “AfriSpeech-200 is licensed under a CC BY-NC-SA 4.0 license.”
- **Medical terms can be misheard even when overall word error rate (WER) looks low.** [Afonja et al., Interspeech 2024, abstract](https://www.isca-archive.org/interspeech_2024/afonja24_interspeech.html): “Our analysis reveals that despite some models achieving low overall word error rates (WER), errors in clinical entities are higher, potentially posing substantial risks to patient safety.”
- **Clinical fine-tuning reduced medical WER by 25 to 34% relative in that study.** [Afonja et al., abstract](https://www.isca-archive.org/interspeech_2024/afonja24_interspeech.html): “fine-tuning on accented clinical speech improves medical WER by a wide margin (25-34 % relative)”.
- **General-domain fine-tuning alone made clinical results worse.** [Afonja et al., fine-tuning results](https://www.isca-archive.org/interspeech_2024/afonja24_interspeech.pdf#page=4): “Our results show that fine-tuning the ASR models on the general domain accented speech alone, in fact, worsens the WER, M-WER, M-CER, and Recall on clinical speech.”

## AfriSpeech-MultiBench (2025)

- **Read these as overall WER on the indicated speech subsets, not as error rates on individual medical words or names.** [Ashungafac et al., published paper, Tables 4 and 5](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8): “Word Error Rate (WER %) for each model on the medical domain subsets of AfriSpeech-MultiBench” and “Word Error Rate (WER %) for each model on African named entites and Financial domain subsets of AfriSpeech-MultiBench.” Intron authored the paper (author affiliation: “Intron Health”).

| Model | Medical average WER (%) | African-name subset WER (%) | Primary source |
| --- | ---: | ---: | --- |
| Intron Sahara | “19.46” | “24.24” | [Ashungafac et al., “Intron-Sahara” row, “Average” and “Name” columns](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8) |
| Intron Sahara V2 | “15.25” | “12.4” | [Ashungafac et al., “Intron-Sahara V2” row, “Average” and “Name” columns](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8) |
| GPT-4o Transcribe | “24.79” | “67.43” | [Ashungafac et al., “GPT-4o Transcribe” row, “Average” and “Name” columns](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8) |
| Gemini 2.0 Flash | “23.58” | “74.12” | [Ashungafac et al., “Google Gemini-2.0 Flash” / “Google Gemini-2.0-Fl” rows, “Average” and “Name” columns](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8) |
| Whisper large-v3 | “27.19” | “73.1” | [Ashungafac et al., “Whisper-large-v3” row, “Average” and “Name” columns](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=8) |

- **Use the table values, not the nearby prose or the separate “Names” column.** [Ashungafac et al., medical results and tables](https://aclanthology.org/2025.ijcnlp-long.190.pdf#page=5): the medical prose says “overall average of 15.26%” for Sahara V2, versus “15.25” in Table 4. Table 3 labels its AfriNames column “Names”; the values above use Table 5's “Name” column.

## Intron training claims

- **Sahara training scale, as reported by Intron:** [Intron's Sahara launch](https://www.intron.io/sahara/): “trained on thousands of hours of proprietary audio from 18,000+ speakers, across 300+ non-native English accents from 30+ African countries.”
- **Intron's broader training dataset, as reported by its founder:** [Tobi Olatunji's announcement](https://www.linkedin.com/posts/tobi-olatunji-md_intron-health-gets-backing-for-its-speech-recognition-activity-7222298961171165190-wPov): “With a robust dataset of over 3.5 million audio clips from 18k+ contributors in 29 countries, we've been able to train our algorithms for effective deployment across various regions.”
- **Not confirmed: the exact Sahara training-hour count.** [Intron's launch](https://www.intron.io/sahara/) says “thousands of hours of proprietary audio”; do not use the more precise figure from the pitch plan as a verified Sahara count.

## MedGemma 2

- **Google released MedGemma 2 on December 3, 2026.** [Google launch announcement](https://blog.google/innovation-and-ai/technology/health/medgemma-2/), dated “Dec 03, 2026”: “Today, we’re releasing MedGemma 2, our most advanced open model for health AI developers.”
- **E4B accepts audio directly; the larger A4B does not.** [Google model card, “Input modalities” row](https://developers.google.com/health-ai-developer-foundations/medgemma/model-card): E4B, “Text, vision (images, volumes, video), and audio.” A4B, “Text and vision (images, volumes, video).”

## Outbreak detection and connectivity

- **Guinea Ebola timeline: illness onset preceded identification by nearly three months.** [WHO retrospective](https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic): “A "mysterious" disease began silently spreading in a small village in Guinea on 26 December 2013 but was not identified as Ebola until 21 March 2014.”
- **The local health post had already raised an alert on January 24, 2014.** [WHO retrospective](https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic): “The first alert was raised on 24 January, when the head of the Meliandou health post informed district health officials of five cases of severe diarrhoea with a rapidly fatal outcome.”
- **The ministry first issued an alert on March 13, 2014.** [WHO retrospective](https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic): “The Ministry of Health issued its first alert to the unidentified disease on 13 March 2014.”
- **Guinea alerted WHO on March 22; WHO made the public announcement on March 23, 2014.** [WHO retrospective](https://www.who.int/news-room/spotlight/one-year-into-the-ebola-epidemic/origins-of-the-2014-ebola-epidemic): “That same day, the government alerted WHO” (the day after the March 21 lab finding); “When WHO publicly announced the outbreak on its website on 23 March”.
- **In the five-country 7-1-7 study, median time to detect was 6 days, but the longest delay was 157 days.** [Bochner et al., study abstract](https://pmc.ncbi.nlm.nih.gov/articles/PMC10156425/#abstract1): “Of 41 public health events assessed, 22 (54%) met a target of 7 days to detect (median 6 days [range 0–157])”. The study reviewed selected events in “Brazil, Ethiopia, Liberia, Nigeria, and Uganda”, not a representative sample of all outbreaks.
- **Sub-Saharan Africa's mobile broadband coverage gap was 9%, separate from the 66% usage gap.** [GSMA, State of Mobile Internet Connectivity 2026, p. 16](https://www.gsma.com/somic/wp-content/uploads/2026/09/The-State-of-Mobile-Internet-Connectivity-2026.pdf#page=16): “Sub-Saharan Africa continues to be the region with the lowest percentage of the population using mobile internet, at only 25%. It has both the largest usage gap and largest coverage gap, at 66% and 9% respectively.” GSMA defines coverage gap as “Those who live in an area not covered by a mobile broadband network”.
- **Earlier GSMA estimate: 10% in 2024.** [GSMA, State of Mobile Internet Connectivity 2025 Overview, p. 16](https://www.gsma.com/somic/wp-content/uploads/2025/09/The-State-of-Mobile-Internet-Connectivity-2025-Overview-Report.pdf#page=16): “Despite this progress, Sub-Saharan Africa remains the region with the highest coverage gap, at 10%.”
- **Not confirmed: historical mobile broadband coverage in Meliandou or Guéckédou.** [GSMA's regional report](https://www.gsma.com/somic/wp-content/uploads/2026/09/The-State-of-Mobile-Internet-Connectivity-2026.pdf#page=16) describes “Sub-Saharan Africa”; do not apply the regional percentage to either location.
