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
