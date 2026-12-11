"""Is a run healthy? Decides when the workflow should fail and open an issue."""

from __future__ import annotations

from datetime import datetime
from statistics import median

# A run that collects fewer than this share of the usual number of games is suspicious.
MIN_SHARE_OF_USUAL = 0.7
# More than this share of failed requests in one run means something is wrong upstream.
MAX_FAILED_SHARE = 0.10
# How many previous runs make "usual".
HISTORY = 8


def check_counts(ok: int, expected: int, failed: int, previous_ok: list[int]) -> list[str]:
    """Problems with one run, compared with its own recent history. Empty list = healthy."""
    problems = []
    if expected == 0:
        problems.append("nothing to collect: the catalog is empty")
        return problems
    if failed / expected > MAX_FAILED_SHARE:
        problems.append(f"{failed} of {expected} requests failed ({failed / expected:.0%})")
    recent = [p for p in previous_ok[-HISTORY:] if p > 0]
    if len(recent) >= 3:
        usual = median(recent)
        if ok < MIN_SHARE_OF_USUAL * usual:
            problems.append(
                f"only {ok} games answered, usual is about {usual:.0f} "
                f"(threshold {MIN_SHARE_OF_USUAL:.0%})"
            )
    return problems


def catalog_shrank(new_size: int, previous_size: int) -> str | None:
    """A broken crawl must not wipe the catalog: refuse a sudden large drop."""
    if previous_size and new_size < MIN_SHARE_OF_USUAL * previous_size:
        return (
            f"new catalog has {new_size} games, previous had {previous_size}; "
            "refusing to overwrite it"
        )
    return None


# Snapshots are due every 6 hours; GitHub's scheduler is best-effort and can delay or drop
# runs, so the workflow fires hourly and skips when the last snapshot is this recent.
MIN_GAP_HOURS = 5.0
# No snapshot for this long means the schedule is broken, even if no run failed. It was 12 h,
# but in practice GitHub fires the hourly cron only every 8-16 hours (gaps of 14.4, 15.4 and
# 15.6 h on 2026-12-10/11), so 12 h raised false alarms; a whole day without one is real.
MAX_GAP_HOURS = 24.0


def hours_since_last(runs: list[dict], kind: str, now: datetime) -> float | None:
    """Hours since the last run of `kind` that collected anything; None if there is none."""
    times = [
        datetime.fromisoformat(r["started_utc"])
        for r in runs
        if r.get("kind") == kind and int(r.get("ok") or 0) > 0
    ]
    if not times:
        return None
    return (now - max(times)).total_seconds() / 3600


def staleness(hours: float | None, max_hours: float = MAX_GAP_HOURS) -> str | None:
    if hours is not None and hours > max_hours:
        return f"the last players snapshot is {hours:.1f} h old (limit {max_hours:.0f} h)"
    return None
