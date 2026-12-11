import json
from datetime import datetime, timedelta

from horror_radar import site_export, storage
from horror_radar.site_export import Movement, is_mover, pick_reference

T0 = datetime(2026, 12, 8, 0, 0)


def test_reference_is_the_snapshot_closest_to_a_day_earlier():
    snaps = [T0, T0 + timedelta(hours=6), T0 + timedelta(hours=23), T0 + timedelta(hours=30)]
    assert pick_reference(snaps, snaps[-1]) == T0 + timedelta(hours=6)


def test_no_reference_when_nothing_is_near_a_day_earlier():
    snaps = [T0, T0 + timedelta(hours=10)]
    assert pick_reference(snaps, snaps[-1]) is None
    assert pick_reference([T0], T0) is None


def test_movement_and_floor():
    assert Movement(120, 60).pct == 1.0
    assert Movement(None, 60).change is None
    assert Movement(5, 0).pct is None
    assert is_mover(Movement(120, 60))
    assert not is_mover(Movement(9, 2))  # tiny numbers are noise
    assert not is_mover(Movement(60, 120))  # falling
    assert not is_mover(Movement(400, 5))  # from almost nothing: below the "before" floor


def test_export_site_end_to_end(tmp_path):
    root, out = tmp_path / "repo", tmp_path / "site"
    paths = storage.Paths(root)
    paths.data.mkdir(parents=True)
    paths.catalog.write_text(
        "appid,name,release_date,reason,horror_rank,horror_tag,top_tags,in_steamspy,first_seen\n"
        "1,Rising,2026-11-20,new_release,1,Horror,Horror|Co-op,0,2026-12-07\n"
        "2,Steady,2016-01-01,established,2,Horror,Action|Horror,1,2026-12-07\n"
    )
    paths.runs.write_text("started_utc,kind,expected,ok,no_data,failed,seconds\n")
    schema = "ts TIMESTAMP, appid INTEGER, players INTEGER"
    for hours, rising, steady in [(0, 40, 1000), (12, 70, 900), (24, 200, 1000)]:
        ts = T0 + timedelta(hours=hours)
        storage.write_parquet(paths.players_file(ts), schema, [(ts, 1, rising), (ts, 2, steady)])
    review_schema = (
        "appid INTEGER, reviews_total INTEGER, reviews_pct_positive SMALLINT, "
        "steamspy_positive INTEGER, steamspy_negative INTEGER"
    )
    storage.write_parquet(
        paths.reviews_file(T0), review_schema, [(1, 10, 90, None, None), (2, 500, 80, 1, 1)]
    )
    # The next day's file has the newer discount column; the older one lacks it.
    storage.write_parquet(
        paths.reviews_file(T0 + timedelta(days=1)),
        review_schema + ", discount SMALLINT",
        [(1, 12, 90, None, None, 30), (2, 510, 80, 1, 1, 0)],
    )

    summary = site_export.export_site(root, out)

    assert summary["snapshots"] == 3
    assert summary["players_now"] == 1200
    assert summary["lists"]["moving"] == [1]
    assert summary["lists"]["most_played"] == [2, 1]
    assert summary["lists"]["new_releases"] == [1]
    games = {g["id"]: g for g in json.loads((out / "games.json").read_text())}
    assert games[1]["p"] == 200 and games[1]["p24"] == 40 and games[1]["d24"] == 4.0
    assert games[2]["pk7"] == 1000
    assert (games[1]["disc"], games[2]["disc"]) == (30, None)
    series = json.loads((out / "series.json").read_text())
    # 24-hour windows back from the latest snapshot (T0+24h): T0 is one window back, +12h
    # and +24h share the newest one, whose value is the higher of the two.
    assert series["1"][-2:] == [40, 200]
    assert series["1"][:-2] == [None] * (site_export.SERIES_DAYS - 2)
    assert "rising" in summary["lists"]
    detail = json.loads((out / "games" / "1.json").read_text())
    assert detail["tags"] == ["Horror", "Co-op"]
    assert [p for _, p in detail["players"]] == [40, 70, 200]
    assert detail["reviews"] == [["2026-12-08", 10, 90], ["2026-12-09", 12, 90]]


def test_export_reports_writes_newest_first(tmp_path):
    from horror_radar.site_export import export_reports

    src = tmp_path / "reports"
    src.mkdir()
    for week in ("2026-W49", "2026-W50"):
        (src / f"{week}.json").write_text(json.dumps({"facts": {"week": week}}))
    assert export_reports(src, tmp_path / "out") == ["2026-W50", "2026-W49"]
    assert (tmp_path / "out" / "2026-W49.json").exists()
    assert export_reports(tmp_path / "missing", tmp_path / "out2") == []
