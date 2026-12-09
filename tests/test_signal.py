import json
from pathlib import Path

import pytest

from horror_radar.signal import Params, evaluate, rank, replay

CASES = json.loads((Path(__file__).parent / "fixtures" / "signal_cases.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_cases(case):
    # The same cases run against web/src/signal.ts, so both implementations agree.
    p = Params(**case["params"])
    r = evaluate(case["days"], p)
    if case["expect"] is None:
        assert r is None
        return
    e = case["expect"]
    assert r.recent == pytest.approx(e["recent"])
    assert r.baseline == pytest.approx(e["baseline"])
    assert r.ratio == pytest.approx(e["ratio"])
    assert r.young == e["young"]
    assert r.passes(p) == e["passes"]


def test_rank_orders_by_ratio_and_drops_failures():
    series = {
        1: [100] * 10 + [300] * 3,  # x2.8
        2: [100] * 10 + [500] * 3,  # x4.6
        3: [100] * 13,  # flat
        4: [1] * 10 + [9] * 3,  # below the players floor
    }
    assert rank(series, Params()) == [2, 1]
    assert rank(series, Params(), limit=1) == [2]


def test_replay_counts_days_and_flags_each_start_once():
    p = Params(window=1, baseline_days=3, min_players=50, min_ratio=1.5)
    series = {
        # flat, then a jump that holds for 3 days, then back to normal
        1: [100, 100, 100, 100, 300, 300, 300, 100, 100, 100, 100, 100],
        2: [100] * 12,
    }
    counts, flags = replay(series, p, follow=3)
    # first evaluable day is index 3 (needs 3 baseline days and a 1-day window)
    assert len(counts) == 12 - 4 + 1
    assert sum(counts) == 2  # passes on days 4 and 5; by day 6 the baseline caught up
    assert [(f.appid, f.day) for f in flags] == [(1, 4)]
    assert flags[0].after == pytest.approx((300 + 300 + 100) / 3)


def test_replay_leaves_after_empty_near_the_end():
    p = Params(window=1, baseline_days=3)
    _, flags = replay({1: [100, 100, 100, 100, 100, 400]}, p, follow=3)
    assert len(flags) == 1 and flags[0].after is None
