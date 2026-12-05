"""Alarm episodes, false alarm rates on null worlds, and days to alert on cluster worlds."""

import numpy as np

DAYS_PER_MONTH = 30.44


def episodes(alarm_days, merge_days: int = 7) -> int:
    """Count investigations: an alarm counts unless one was already counted in the previous merge_days.

    A detector that stays on is charged one investigation per week, so a permanently raised alarm cannot
    pass as a single false alarm; a weekly detector alarming two weeks running is charged twice.
    """
    n, last = 0, None
    for d in alarm_days:
        if last is None or d - last >= merge_days:
            n += 1
            last = d
    return n


def false_alarms_per_month(series, threshold: float, start: int, n_days: int) -> float:
    """series: list of (days, scores) on null worlds; evaluated on days [start, n_days)."""
    total = 0
    for days, scores in series:
        m = (days >= start) & (days < n_days) & (scores >= threshold)
        total += episodes(days[m])
    return total / (len(series) * (n_days - start) / DAYS_PER_MONTH)


def first_alert(days, scores, threshold: float, start: int):
    m = (days >= start) & (scores >= threshold)
    return int(days[m][0]) if m.any() else None


def summarize(delays, sizes_at_alert, reached10, reached30, onset10, onset30, alerts):
    """delays: days from first case to alert (inf if none). onsetN: day of the Nth case (None if never)."""
    d = np.asarray(delays, dtype=float)
    det = np.isfinite(d)
    before10 = [a is not None and a < o for a, o, r in zip(alerts, onset10, reached10) if r]
    before30 = [a is not None and a < o for a, o, r in zip(alerts, onset30, reached30) if r]
    return {
        "median_days": float(np.median(d)) if det.mean() >= 0.5 else None,
        "p90_days": float(np.percentile(d, 90)) if det.mean() >= 0.9 else None,
        "detected_within_horizon": float(det.mean()),
        "p_detect_before_10_cases": float(np.mean(before10)) if before10 else None,
        "p_detect_before_30_cases": float(np.mean(before30)) if before30 else None,
        "n_reached_10": int(sum(reached10)),
        "n_reached_30": int(sum(reached30)),
        "median_cases_at_alert": float(np.median([s for s in sizes_at_alert if s is not None]))
        if any(s is not None for s in sizes_at_alert) else None,
    }
