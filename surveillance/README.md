# Detection benchmark: how many days earlier?

**Question.** On the same simulated outbreaks, how many days earlier does record-level CHW reporting with
linked signals raise an alert than today's status quo (weekly facility aggregates)?

**Answer on this simulator (headline, false alarms matched at no more than 0.1 per district-month).**
One command reproduces every number on this page: `uv run python bench.py --all` (seeded; main benchmark,
sensitivity sweep, then `results/headline.json`, `results/ledger_fragment.json` and the chart
`results/detection.svg`). Every number below is a field of `results/headline.json`, which is derived only from
`results/detection.json` and `results/sensitivity.json`; `uv run pytest -q` fails if any of them drift
(900 cluster worlds, 200 null worlds of 365 days = 2,398 district-months).

![Days from first case to alert, simulated](results/detection.svg)

| Detector | Median days, first case to alert | 90th pct | P(alert before 10 cases) | P(alert before 30 cases) | False alarms / district-month |
|---|---|---|---|---|---|
| A. Status quo: weekly facility aggregates, delayed and incomplete, EARS C2 | 55 | missed > 10% | 0.08 | 0.20 | 0.095 |
| A'. Same aggregates, district count threshold | 55 | missed > 10% | 0.05 | 0.14 | 0.053 |
| B. Weekly aggregates, no delay, complete, EARS C2 | 41 | missed > 10% | 0.11 | 0.33 | 0.083 |
| C. Daily CHW records, server linked-cluster rule | **28** | 74 | **0.26** | **0.92** | 0.052 |
| C'. Daily CHW records, space-time permutation scan | 47 | missed > 10% | 0.15 | 0.43 | 0.092 |

**Paired on the same worlds**, the server linked-cluster rule alerts a median **21 days earlier** than the
status quo (IQR 9 to 38 days; earlier in 84% of worlds, a miss counted as day 120). Of the 27-day gap in
medians, removing reporting delay and missing reports (B) recovers 14 days; the other 13 come from daily
record-level reports grouped by a linking rule instead of one weekly district total. The scan alone (C') is
only 7 days earlier than A (IQR -10 to 23).

## Assumptions in plain words
This is a simulator, not field data. These are the choices it makes; change any of them and the days change.
All values are in `results/detection.json` under `params` and `grid`.
- **Place.** One district laid out on 927 real place names and coordinates from OpenStreetMap (Gueckedou,
  Guinea). No real people, no real case data: every patient is made up.
- **Everyday illness.** About 30 sick people a day seek care across the district, fewer at weekends, with a
  +-30% seasonal swing. 4% of them look unusual (a warning sign such as "fits no protocol"), so the detectors
  always have background noise to ignore.
- **The outbreak is a made-up chain, not a disease.** Each case leads to on average R later cases (R is 1.3,
  1.6 or 2.0) about G days later (G is 7 or 12). These are a plain grid of numbers chosen to span slow and fast
  chains; they are not the properties of any pathogen, and the simulator never names or models one. There is
  one funeral early on, and cases spread within households, villages and to nearby villages. Only chains that
  reach 10 cases are kept, capped at 200.
- **Sick people seek care** 0 to 3 days after they fall ill. 70% of outbreak cases show a warning sign.
- **Health worker channel (ours).** 70% of outbreak cases are seen by a community health worker, whose record
  reaches the server 0 to 3 days later (the phone queues it while offline). The worker records the household
  every time and the funeral 80% of the time.
- **Clinic channel (today).** 50% of cases visit one of 15 clinics. Each clinic sends a weekly total; 75% of
  those reports arrive on time, and the district reviews each week 7 days after it ends.
- **Fair comparison.** Both channels see the same simulated people and use the same definition of "unusual".
  Every detector is tuned to the same alarm budget: at most 0.1 false alarms per district-month, measured on
  outbreak-free years.
- **Scoring.** Days from the first case to the first alert, followed for 120 days. In the paired comparison a
  missed outbreak counts as day 120, which can only understate the gap.
- **What moves the answer most** is health worker coverage: at 40% coverage the gain drops to 14.5 days
  (sensitivity table below).

**What drives the gain (sensitivity, `results/sensitivity.json`, 300 cluster and 100 null worlds per row,
one assumption changed at a time; rows that change a random draw re-draw the worlds, so A also moves by
noise of about one week, the weekly review step):**

| Scenario | A median | C median | Paired A minus C |
|---|---|---|---|
| Baseline | 55 | 27 | 20 |
| Funeral mentioned by 40% (not 80%) | 55 | 27 | 20 |
| Households recorded for 50% | 55 | 27 | 20 |
| No household or event recorded at all | 55 | 28 | 19 |
| Funeral draws 80% of attendees from anywhere in the district | 55 | 29 | 21 |
| Same, and no household or event recorded | 55 | 32 | 20.5 |
| CHW sees 40% of cases (not 70%) | 48 | 32.5 | 14.5 |
| Faster status quo: 3-day review, 90% on time | 47.5 | 27 | 16 |
| Twice the background unusual cases (8%) | 55 | 34 | 21 |

Honest reading: in this simulator the explicit household and funeral fields add about one day, because
cluster cases are close together and the server rule already links unusual cases seen within 7 days in the
same or a nearby village (2 km). The gain comes from daily, per-patient reports with warning signals and a
rule that chains nearby unusual cases. Even when the funeral draws people from across the district,
dropping the links costs only 3 days: after the funeral, each scattered attendee seeds a local chain of
nearby cases that the proximity rule catches on its own. Links would matter more for sparse, fast
scattering (few cases per village), which this generic branching process rarely produces.
CHW coverage is the assumption that moves the result most.

Diagnostic chart with every detector and the speed vs false alarm tradeoff: `results/detection.png`.

## What is simulated
- **Map.** The synthetic Gueckedou district already used by `server/`: 927 real OpenStreetMap places
  (`dashboard/geo/gueckedou.geojson`), weighted by place size (town 5, village 2, hamlet 1).
- **Background illness.** Poisson counts of ill people per place per day, mean 30 per day district-wide,
  times a weekly cycle (Sunday 0.55, Saturday 0.85) and a +-30% seasonal sine wave with a random phase.
  4% of background cases look unusual (carry a contract signal such as `out_of_protocol`). Background
  households, funerals (0.6 per day) and market days create chance links, as in `server/sentinel/replay.py`.
- **Injected cluster.** A generic branching process: each case causes a geometric number of later cases with
  mean R, spaced by a gamma delay with mean G days. Grid: R in {1.3, 1.6, 2.0}, G in {7, 12}, 150 worlds per
  cell. The first case's household holds one funeral 5 to 8 days later; 70% of that case's offspring are
  funeral attendees from the home or a neighbouring village. Later cases go to the same household (40%),
  a new household in the same village (30%) or a nearby village (30%). Worlds are redrawn until the cluster
  reaches 10 cases (clusters that die out at 3 cases are not the question); capped at 200 cases.
  No disease names, no pathogen parameters: R and G are a plain grid.
- **Same people, two channels.** Each cluster case presents as unusual with probability 0.7. Each case is
  seen by a CHW with probability 0.7 (record uploaded 0 to 3 days later, offline queue) and independently
  attends a facility with probability 0.5 (counted in that week's aggregate). Both channels use the same
  "unusual" case definition, so the status quo is not handicapped on case definition.

## Detectors
- **A (status quo).** Places map to 15 facility catchments. Each facility's weekly count reaches the district
  review with probability 0.75, and week w is reviewed 7 days after it ends. IDSR is built on weekly
  facility-to-district aggregate reporting and tracks report completeness and timeliness as core
  indicators; the 0.75 and 7 days are our assumptions, chosen to be generous. For scale, real detection
  is slow: WHO AFRO, 296 outbreaks 2017 to 2019, median 8 days (IQR 2 to 28); 7-1-7 study, 41 events in
  5 countries, median 6 days, range 0 to 157, only 54% met the 7-day target
  (https://pmc.ncbi.nlm.nih.gov/articles/PMC10156425/, recorded in `docs/decisions.md`). In Guinea 2014 the
  health post alerted the district about 4 weeks in, and the outbreak was identified about 12 weeks in
  (`docs/problems.md`). Alert rule: CDC EARS C2 (this week vs weeks t-9 to t-3, sd floor 1), or a plain
  district count threshold (A').
- **B.** The same weekly aggregates with no delay and every report complete: isolates the cost of weekly
  aggregation itself.
- **C.** Daily CHW records in the contract shape, fed one by one into the unmodified server alert engine
  (`server/sentinel/engine.py`: unusual cases linked by household, shared event, or same or nearby village
  within 7 days; alert when a linked group reaches `alert_size` cases across at least 2 households).
  The threshold swept is `alert_size`; the server default is 5.
- **C'.** A prospective Kulldorff space-time permutation scan (`detection/scan.py`) on daily CHW records:
  circles of up to 10 nearest places within 8 km, times windows of 1 to 14 days ending today, inside a
  56-day study window. Uses no links, only where and when.

## Metrics
- Days from the first case's onset to the first alert at or after it (any alert counts, for every detector,
  so district-level A and B are not penalised for not locating the cluster). Follow-up 120 days; misses
  are plotted past the horizon and make the 90th percentile undefined.
- P(alert before the cluster reaches 10 or 30 cases), counting all cluster cases, seen or not.
- False alarms per district-month on null worlds (no cluster), counting investigations: an alarm counts
  unless one was already counted in the previous 7 days, so an alarm that stays on is charged once a week. Every detector's threshold is set to the lowest value whose false
  alarm rate is at most the target; the full sweep (the ROC-style tradeoff) is in the json and the right panel.

## Limits (read before quoting)
- Everything is synthetic. The numbers measure detectors under our assumptions, not field performance.
  The ranking is the claim, not the exact days.
- The linked rule's advantage here does not depend on household or funeral recall (see sensitivity); it does
  depend on CHW coverage and on cluster cases being geographically close.
- Status-quo parameters (0.75 complete on time, 7-day review lag, 50% facility attendance, one weekly C2 at
  district level) are assumptions. Real 7-1-7 detection medians (6 to 8 days) are faster than our A
  because they count events that were detected, often by an alert clinician on a recognisable notifiable
  disease, not by a statistic on aggregates. Our A is the aggregate-statistic channel only.
- The scan alone underperforms here: the cluster spreads through households and a funeral across a few
  places, while background unusual cases are sparse across 927 places. Its expected advantage (finding
  clusters without links) is not exercised by this cluster shape.
- Discrete thresholds: the linked rule's matched false alarm rate (0.052) sits below the 0.1 target, which
  only handicaps it (its next threshold, 3, exceeds the target).
- One district. Thresholds are tuned on the same null worlds they are scored on (one number per detector).

## Run
```
cd surveillance
uv sync
uv run pytest -q                 # simulator, scan, and every quoted number traced to results/
uv run python bench.py --all     # the one command: about 12 minutes on 8 CPU cores, rewrites results/*
uv run python bench.py           # main benchmark only (about 3 minutes), then headline and chart
uv run python bench.py --sensitivity   # sensitivity sweep only, then headline and chart
```
Outputs in `results/`: `detection.json` (full sweep and per-world delays), `sensitivity.json`,
`headline.json` (every quoted number), `ledger_fragment.json` (the same numbers in `results/ledger.json`
format, `src` pointing at `headline.json`, for HQ to paste under a `detection` key), `detection.svg` (the
results-page chart, Apple Health light style, self-contained, no fonts or scripts loaded) and `detection.png`
(diagnostic).
