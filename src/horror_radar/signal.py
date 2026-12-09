"""The take-off signal: is a game being played much more than its own recent normal?

Input is one value per 24-hour window (the highest player count seen in it), oldest first,
`None` where there is no data. The windows are counted back from the latest snapshot, so the
newest one is always a full day.

    recent   = mean of the last `window` days
    baseline = for each of those days, the median of the same weekday in the previous
               `baseline_days // 7` weeks; then the mean of those
    ratio    = (recent + smoothing) / (baseline + smoothing)

Same weekday, because weekends lift most games by x1.3-x1.5: against a plain median of the
previous 14 days, every Friday-to-Monday window looked like a take-off (backtest: 36 games
passing on a Monday against 11-17 midweek). See docs/signal.md.

The smoothing keeps 2 -> 8 players from looking like a 4x take-off. A game passes when
`recent >= min_players` and `ratio >= min_ratio`; games pass in order of ratio.

The website runs the same formula in web/src/signal.ts with the parameters on sliders; both
are checked against tests/fixtures/signal_cases.json.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

# Fewer reference days than this: the comparison is shaky, and the result says so ("young").
MIN_BASELINE_DAYS = 3


@dataclass(frozen=True)
class Params:
    window: int = 3
    baseline_days: int = 14  # used in whole weeks
    min_players: int = 50
    min_ratio: float = 1.5
    smoothing: float = 10.0


@dataclass(frozen=True)
class Result:
    recent: float
    baseline: float
    ratio: float
    young: bool  # fewer than MIN_BASELINE_DAYS reference days

    def passes(self, p: Params) -> bool:
        return self.recent >= p.min_players and self.ratio >= p.min_ratio


def evaluate(days: list[int | None], p: Params) -> Result | None:
    """The comparison for one game, or None when there is nothing to compare."""
    n = len(days)
    if p.window < 1 or n <= p.window:
        return None
    recent_vals = [v for v in days[-p.window :] if v is not None]
    per_day: list[float] = []
    references = 0
    for j in range(n - p.window, n):
        refs = [
            v
            for k in range(1, p.baseline_days // 7 + 1)
            if j - 7 * k >= 0 and (v := days[j - 7 * k]) is not None
        ]
        if refs:
            per_day.append(float(median(refs)))
            references += len(refs)
    if not recent_vals or not per_day:
        return None
    recent = sum(recent_vals) / len(recent_vals)
    baseline = sum(per_day) / len(per_day)
    ratio = (recent + p.smoothing) / (baseline + p.smoothing)
    return Result(recent, baseline, ratio, references < MIN_BASELINE_DAYS)


def rank(series: dict[int, list[int | None]], p: Params, limit: int = 20) -> list[int]:
    """Appids that pass, strongest first."""
    scored = []
    for appid, days in series.items():
        r = evaluate(days, p)
        if r and r.passes(p):
            scored.append((r.ratio, r.recent, appid))
    scored.sort(reverse=True)
    return [appid for _, _, appid in scored[:limit]]


@dataclass(frozen=True)
class Flag:
    appid: int
    day: int  # index into the series of the day the game first passed
    result: Result
    after: float | None  # mean of the `follow` days after, None if not all seen yet


def replay(
    series: dict[int, list[int | None]], p: Params, follow: int = 7
) -> tuple[list[int], list[Flag]]:
    """Run the signal as if each past day were today.

    Returns how many games passed on each day that has a full baseline behind it, and each
    time a game started passing (it did not pass the day before), with the mean of the
    `follow` days after, to see whether the take-off held.
    """
    length = max((len(d) for d in series.values()), default=0)
    first = p.window + p.baseline_days
    counts = [0] * max(0, length - first + 1)
    flags: list[Flag] = []
    for appid, days in series.items():
        was = False
        for end in range(first, len(days) + 1):
            r = evaluate(days[:end], p)
            now = bool(r and r.passes(p))
            if now:
                counts[end - first] += 1
                if not was:
                    nxt = [v for v in days[end : end + follow] if v is not None]
                    full = end + follow <= len(days) and nxt
                    after = sum(nxt) / len(nxt) if full else None
                    flags.append(Flag(appid, end - 1, r, after))
            was = now
    return counts, flags
