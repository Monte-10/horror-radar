from datetime import UTC, datetime, timedelta

from horror_radar.sources.steamcharts import parse_chart

NOW = datetime(2026, 12, 9, 12, 0)


def ms(dt: datetime) -> int:
    return int(dt.replace(tzinfo=UTC).timestamp() * 1000)


def test_samples_one_hourly_point_per_6h_and_keeps_daily():
    data = [
        [ms(NOW - timedelta(days=200)), 99999],  # monthly: dropped
        [ms(datetime(2026, 10, 20)), 400],  # daily region
        [ms(datetime(2026, 12, 8, 13, 4)), 120],
        [ms(datetime(2026, 12, 8, 14, 2)), 180],  # same 12:00 bucket: one sample, the first
        [ms(datetime(2026, 12, 8, 19, 1)), 90],  # sparse hours still land in their bucket
    ]
    points = [(p.ts, p.players, p.kind) for p in parse_chart(data, NOW)]
    assert points == [
        (datetime(2026, 10, 20), 400, "daily"),
        (datetime(2026, 12, 8, 12), 120, "6h"),
        (datetime(2026, 12, 8, 18), 90, "6h"),
    ]


def test_unknown_or_new_games_give_nothing():
    assert parse_chart({"error": "not found"}, NOW) == []
    assert parse_chart([], NOW) == []
    assert parse_chart([[1, None]], NOW) == []
