# surveillance/ STATUS (detection benchmark)

## Done
- Seeded simulator on the server's Gueckedou map: Poisson background (weekly + seasonal), generic branching
  clusters with one shared funeral, grid R {1.3, 1.6, 2.0} x G {7, 12} days (`detection/world.py`).
- Detectors on the same worlds: A status quo (weekly facility aggregates, 75% on time, 7-day review lag,
  EARS C2 or count threshold), B (no delay), C (unmodified `server/sentinel/engine.py` rule on daily CHW
  records), C' (Kulldorff space-time permutation scan, `detection/scan.py`).
- Thresholds matched on false alarms per district-month; full sweep saved. `results/detection.json`, `results/detection.png`.
- README with assumptions and limits.

## Headline (false alarms <= 0.1 per district-month, 900 cluster worlds, 200 null worlds x 365 days)
- Median days first case to alert: status quo 48, no-delay weekly 41, linked CHW records 26, scan 46.
- Paired: linked records alert a median 20 days earlier than the status quo (IQR 8 to 39), earlier in 84% of worlds.
- P(alert before 30 cases): status quo 0.21, linked records 0.92.

## Gate
`cd surveillance && uv run pytest -q && time uv run python bench.py`
- pytest: 12 passed (planted cluster found p <= 0.01, null calibration at nominal 5%, determinism by seed).
- bench: 900 + 200 worlds in 126 s on 8 CPU cores (gate: under 10 minutes).

## Next
- Sensitivity: worse event recall, lower CHW coverage, faster status quo review.
- Combined detector (linked rule OR scan).

## Blockers
None.

## On stage (plain English)
We simulated 900 outbreaks in the real villages of Gueckedou, each one a chain of unusual cases linked by
households and a funeral, mixed into a year of normal illness. The way it works today, clinics send weekly
totals to the district; that raised an alarm a median 48 days after the first case. When health workers
file one record per patient, with who lives together and who went to which funeral, our alert fired at
26 days, a median of 20 days earlier on the same outbreaks, at the same false alarm rate. Before an
outbreak reached 30 people we caught 92% of them; weekly totals caught 21%.
