from horror_radar import health


def test_healthy_run():
    assert health.check_counts(980, 1000, 5, [990, 1000, 985, 992]) == []


def test_too_many_failures():
    [problem] = health.check_counts(800, 1000, 200, [990, 1000, 985])
    assert "200 of 1000" in problem


def test_far_fewer_games_than_usual():
    problems = health.check_counts(300, 1000, 0, [990, 1000, 985, 992])
    assert any("usual" in p for p in problems)


def test_no_history_no_comparison():
    assert health.check_counts(300, 1000, 0, [990]) == []


def test_empty_catalog():
    assert health.check_counts(0, 0, 0, []) != []


def test_catalog_guard():
    assert health.catalog_shrank(1000, 1100) is None
    assert health.catalog_shrank(100, 1100) is not None
    assert health.catalog_shrank(100, 0) is None  # first build


def _run(ts, kind="players", ok=100):
    return {"started_utc": ts, "kind": kind, "ok": str(ok)}


def test_hours_since_last_players_run():
    from datetime import datetime

    runs = [
        _run("2026-12-08T10:55:00+00:00"),
        _run("2026-12-08T23:31:00+00:00"),
        _run("2026-12-09T03:00:00+00:00", kind="catalog"),
        _run("2026-12-09T04:00:00+00:00", ok=0),  # collected nothing: does not count
    ]
    now = datetime.fromisoformat("2026-12-09T05:31:00+00:00")
    assert health.hours_since_last(runs, "players", now) == 6.0
    assert health.hours_since_last([], "players", now) is None


def test_staleness():
    assert health.staleness(None) is None
    assert health.staleness(6.5) is None
    assert health.staleness(15.6) is None  # GitHub's usual scheduler gap: not an alarm
    assert "25.0 h" in health.staleness(25.0)
