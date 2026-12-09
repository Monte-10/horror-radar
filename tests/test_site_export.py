import json
from datetime import date, datetime, timedelta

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

    summary = site_export.export_site(root, out)

    assert summary["snapshots"] == 3
    assert summary["players_now"] == 1200
    assert summary["lists"]["moving"] == [1]
    assert summary["lists"]["most_played"] == [2, 1]
    assert summary["lists"]["new_releases"] == [1]
    games = {g["id"]: g for g in json.loads((out / "games.json").read_text())}
    assert games[1]["p"] == 200 and games[1]["p24"] == 40 and games[1]["d24"] == 4.0
    assert games[2]["pk7"] == 1000
    detail = json.loads((out / "games" / "1.json").read_text())
    assert detail["tags"] == ["Horror", "Co-op"]
    assert [p for _, p in detail["players"]] == [40, 70, 200]
    assert detail["reviews"] == [[str(date(2026, 12, 8)), 10, 90]]
