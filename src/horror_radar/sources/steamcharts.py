"""SteamCharts (https://steamcharts.com): a one-off backfill of recent player history.

Used once, to give every catalog game a baseline before our own snapshots accumulate; the
collectors never call it. `chart-data.json` holds [epoch ms, players] points: monthly for
old history, one a day for roughly the last 60 days, one an hour for roughly the last 30.
We keep the last BACKFILL_DAYS: from the hourly points, the first one in each 6-hour bucket
(one sample per bucket, like our own collector takes, so a day's highest value means the
same in both sources; the bucket maximum would sit systematically above our snapshots), and
the daily points as they are.

SteamCharts publishes no API terms and no robots.txt; we fetch each game once, one request
every 2 seconds, and cache the answers so an interrupted run resumes instead of refetching.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

CHART_URL = "https://steamcharts.com/app/{appid}/chart-data.json"
BACKFILL_DAYS = 60
HOURLY_DAYS = 30  # SteamCharts keeps hourly points for about this long
BUCKET_HOURS = 6


@dataclass(frozen=True)
class HistoryPoint:
    ts: datetime  # naive UTC
    players: int
    kind: str  # "6h" (first hourly point in the bucket) or "daily"


def parse_chart(data: object, now: datetime, days: int = BACKFILL_DAYS) -> list[HistoryPoint]:
    """Turn chart-data.json into points over the last `days`, one hourly point per 6 hours."""
    if not isinstance(data, list):
        return []
    points = sorted(
        (int(p[0]), int(p[1]))
        for p in data
        if isinstance(p, list) and len(p) == 2 and p[1] is not None
    )
    start = now - timedelta(days=days)
    hourly_from = now - timedelta(days=HOURLY_DAYS)
    out: dict[tuple[datetime, str], int] = {}
    for ms, players in points:
        ts = datetime.fromtimestamp(ms / 1000, UTC).replace(tzinfo=None)
        if ts < start:
            continue  # older history is monthly: too coarse to use
        # By age, not by spacing: small games have gaps in their hourly data.
        if ts < hourly_from:
            key = (ts.replace(hour=0, minute=0, second=0, microsecond=0), "daily")
        else:
            bucket = ts.replace(minute=0, second=0, microsecond=0)
            bucket = bucket.replace(hour=bucket.hour - bucket.hour % BUCKET_HOURS)
            key = (bucket, "6h")
            out.setdefault(key, players)  # points are sorted: the first one stays
            continue
        out[key] = max(out.get(key, 0), players)
    return [HistoryPoint(ts, p, kind) for (ts, kind), p in sorted(out.items())]
