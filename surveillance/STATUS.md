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
- Median days first case to alert: status quo 55, no-delay weekly 41, linked CHW records 28, scan 47.
- Paired: linked records alert a median 21 days earlier than the status quo (IQR 9 to 38), earlier in 84% of worlds.
- P(alert before 30 cases): status quo 0.20, linked records 0.92.
- Sensitivity (`results/sensitivity.json`): household and funeral recall barely matter here (proximity links
  carry it); CHW coverage 40% cuts the paired gain to 14.5 days; a faster status quo to 16 days.

## Gate
`cd surveillance && uv run pytest -q && time uv run python bench.py`
- pytest: 12 passed (planted cluster found p <= 0.01, null calibration at nominal 5%, determinism by seed).
- bench: 900 + 200 worlds in 127 s on 8 CPU cores (gate: under 10 minutes). Sensitivity sweep: 390 s.

## Next
- Scenario where the shared event draws people from far apart (where explicit links should matter).
- Combined detector (linked rule OR scan).

## Blockers
None.

## On stage (plain English)
We simulated 900 outbreaks in the real villages of Gueckedou, each one a chain of unusual cases linked by
households and a funeral, mixed into a year of normal illness. The way it works today, clinics send weekly
totals to the district; that raised an alarm a median 55 days after the first case. When health workers
file one record per patient, with warning signs, place and household, our alert linked the unusual cases
and fired at 28 days: a median of 21 days earlier on the same outbreaks, at the same false alarm rate.
Before an outbreak reached 30 people we caught 92% of them; weekly totals caught 20%.
