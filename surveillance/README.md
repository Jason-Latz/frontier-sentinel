# Detection benchmark: how many days earlier?

**Question.** On the same simulated outbreaks, how many days earlier does record-level CHW reporting with
linked signals raise an alert than today's status quo (weekly facility aggregates)?

**Answer on this simulator (headline, false alarms matched at no more than 0.1 per district-month).**
Run `uv run python bench.py`; numbers below are from `results/detection.json`
(900 cluster worlds, 200 null worlds of 365 days = 2,398 district-months).

| Detector | Median days, first case to alert | 90th pct | P(alert before 10 cases) | P(alert before 30 cases) | False alarms / district-month |
|---|---|---|---|---|---|
| A. Status quo: weekly facility aggregates, delayed and incomplete, EARS C2 | 48 | missed > 10% | 0.09 | 0.21 | 0.090 |
| A'. Same aggregates, district count threshold | 55 | missed > 10% | 0.05 | 0.16 | 0.053 |
| B. Weekly aggregates, no delay, complete, EARS C2 | 41 | missed > 10% | 0.12 | 0.32 | 0.080 |
| C. Daily CHW records, server linked-cluster rule | **26** | 66 | **0.29** | **0.92** | 0.024 |
| C'. Daily CHW records, space-time permutation scan | 46 | missed > 10% | 0.15 | 0.44 | 0.089 |

**Paired on the same worlds**, the server linked-cluster rule alerts a median **20 days earlier** than the
status quo (IQR 8 to 39 days; earlier in 84% of worlds, a miss counted as day 120). Removing the
reporting delay alone (B) recovers only 7 of those days: weekly aggregation, not just lateness, is the cost.
The scan alone (C') is only 4 days earlier than A (IQR -14 to 24): linking records is what does the work.

![days to alert](results/detection.png)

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
- False alarms per district-month on null worlds (no cluster), counting alarm episodes (alarms 7 days or
  less apart are one investigation). Every detector's threshold is set to the lowest value whose false
  alarm rate is at most the target; the full sweep (the ROC-style tradeoff) is in the json and the right panel.

## Limits (read before quoting)
- Everything is synthetic. The numbers measure detectors under our assumptions, not field performance.
  The ranking is the claim, not the exact days.
- The linked rule's advantage depends on CHWs recording households and funerals. Here 80% of funeral
  attendees mention the funeral and households are always recorded; worse recall shrinks the gap.
- Status-quo parameters (0.75 complete on time, 7-day review lag, 50% facility attendance, one weekly C2 at
  district level) are assumptions. Real 7-1-7 detection medians (6 to 8 days) are faster than our A
  because they count events that were detected, often by an alert clinician on a recognisable notifiable
  disease, not by a statistic on aggregates. Our A is the aggregate-statistic channel only.
- The scan alone underperforms here: the cluster spreads through households and a funeral across a few
  places, while background unusual cases are sparse across 927 places. Its expected advantage (finding
  clusters without links) is not exercised by this cluster shape.
- Discrete thresholds: the linked rule's matched false alarm rate (0.024) sits below the target, which
  only handicaps it.
- One district. Thresholds are tuned on the same null worlds they are scored on (one number per detector).

## Run
```
cd surveillance
uv sync
uv run pytest -q              # scan finds a planted cluster, null calibration, determinism by seed
uv run python bench.py        # about 2.5 minutes on 8 CPU cores; writes results/
```
