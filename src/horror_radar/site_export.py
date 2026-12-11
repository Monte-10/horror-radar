"""Turns the committed data into the small JSON files the website reads.

    <out>/summary.json        headline numbers and the radar lists
    <out>/games.json          one compact row per catalog game, for the catalog table
    <out>/games/<appid>.json  the same row plus tags and full player and review history

Nothing here is committed: the site workflow runs it and deploys the result to GitHub Pages.
The "moving" list is plain growth against a day earlier with a players floor. Phase 2
replaces it with a proper signal; the page says so.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from horror_radar.db import connect
from horror_radar.signal import Params, rank

# Compare with the snapshot closest to 24 h before the latest one, if one is this close.
DAY_TOLERANCE = timedelta(hours=6)
# A game needs this many players now, and this many a day earlier, to count as "moving":
# going from 2 to 9 players is noise, not news.
MOVER_MIN_NOW = 50
MOVER_MIN_BEFORE = 10
LIST_SIZE = 20
# Days of history per game in series.json: enough for a 7-day window over a 14-day baseline.
SERIES_DAYS = 30


@dataclass(frozen=True)
class Movement:
    now: int | None
    before: int | None

    @property
    def change(self) -> int | None:
        if self.now is None or self.before is None:
            return None
        return self.now - self.before

    @property
    def pct(self) -> float | None:
        if self.change is None or not self.before:
            return None
        return self.change / self.before


def is_mover(m: Movement) -> bool:
    return (
        m.pct is not None
        and m.pct > 0
        and (m.now or 0) >= MOVER_MIN_NOW
        and (m.before or 0) >= MOVER_MIN_BEFORE
    )


def pick_reference(snapshots: list[datetime], latest: datetime) -> datetime | None:
    """The snapshot closest to 24 h before `latest`, within DAY_TOLERANCE."""
    target = latest - timedelta(days=1)
    best = min(snapshots, key=lambda t: abs(t - target), default=None)
    if best is None or best == latest or abs(best - target) > DAY_TOLERANCE:
        return None
    return best


def daily_series(con, latest: datetime, days: int = SERIES_DAYS) -> dict[int, list[int | None]]:
    """Highest player count per game in each 24-hour window, oldest first."""
    rows = con.execute(
        "SELECT appid, CAST(floor(epoch(? - ts) / 86400) AS INTEGER) AS k, max(players) "
        "FROM history WHERE ts <= ? AND ts > ? - INTERVAL (?) DAY GROUP BY ALL",
        [latest, latest, latest, days],
    ).fetchall()
    out: dict[int, list[int | None]] = {}
    for appid, k, peak in rows:
        if 0 <= k < days:
            out.setdefault(appid, [None] * days)[days - 1 - k] = peak
    return out


def _epoch(ts: datetime) -> int:
    return int(ts.replace(tzinfo=UTC).timestamp())


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))


def export_site(root: Path, out: Path) -> dict:
    con = connect(root)
    snapshots = [r[0] for r in con.sql("SELECT DISTINCT ts FROM players ORDER BY ts").fetchall()]
    if not snapshots:
        raise RuntimeError("no players snapshots to export")
    latest = snapshots[-1]
    reference = pick_reference(snapshots, latest)
    week_ago = latest - timedelta(days=7)

    columns = {r[0] for r in con.sql("DESCRIBE catalog").fetchall()}
    # Catalogs built before the image column existed still export, with no images.
    image_col = "COALESCE(CAST(image AS VARCHAR), '')" if "image" in columns else "''"
    catalog = con.sql(
        "SELECT appid, name, release_date, reason, horror_tag, top_tags, first_seen, "
        f"{image_col} FROM catalog"
    ).fetchall()

    now = dict(con.execute("SELECT appid, players FROM players WHERE ts = ?", [latest]).fetchall())
    before = (
        dict(con.execute("SELECT appid, players FROM players WHERE ts = ?", [reference]).fetchall())
        if reference
        else {}
    )
    peak7 = dict(
        con.execute(
            "SELECT appid, max(players) FROM players WHERE ts >= ? GROUP BY appid", [week_ago]
        ).fetchall()
    )

    review_days = [r[0] for r in con.sql("SELECT DISTINCT dt FROM reviews ORDER BY dt").fetchall()]
    last_day = review_days[-1] if review_days else None
    week_day = next((d for d in reversed(review_days) if d <= last_day - timedelta(days=7)), None)
    # Discounts are recorded from 2026-12-10 on; older review files have no such column.
    has_discount = "discount" in {r[0] for r in con.sql("DESCRIBE reviews").fetchall()}
    discount = "discount" if has_discount else "NULL"
    reviews_now = {
        r[0]: (r[1], r[2], r[3])
        for r in con.execute(
            f"SELECT appid, reviews_total, reviews_pct_positive, {discount} FROM reviews "
            "WHERE dt = ?",
            [last_day],
        ).fetchall()
    }
    reviews_week = (
        dict(
            con.execute(
                "SELECT appid, reviews_total FROM reviews WHERE dt = ?", [week_day]
            ).fetchall()
        )
        if week_day
        else {}
    )

    games = []
    for appid, name, release, reason, horror_tag, _tags, first_seen, image in catalog:
        m = Movement(now.get(appid), before.get(appid))
        rev, pct, disc = reviews_now.get(appid, (None, None, None))
        rev_week = reviews_week.get(appid)
        games.append(
            {
                "id": appid,
                "n": name,
                "rd": str(release) if release else None,
                "why": reason,
                "ht": horror_tag,
                "fs": str(first_seen) if first_seen else None,
                "img": image or None,
                "p": m.now,
                "p24": m.before,
                "d24": round(m.pct, 4) if m.pct is not None else None,
                "pk7": peak7.get(appid),
                "rv": rev,
                "rvp": pct,
                "rv7": rev - rev_week if rev is not None and rev_week is not None else None,
                "disc": disc or None,  # % off in the last store crawl
            }
        )

    def top(rows, key, n=LIST_SIZE):
        return [g["id"] for g in sorted(rows, key=key, reverse=True)[:n]]

    with_players = [g for g in games if g["p"] is not None]
    movers = [g for g in with_players if is_mover(Movement(g["p"], g["p24"]))]
    new_releases = [g for g in with_players if g["why"] == "new_release"]
    series = daily_series(con, latest)
    defaults = Params()
    summary = {
        "generated": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "latest": _epoch(latest),
        "reference": _epoch(reference) if reference else None,
        "snapshots": len(snapshots),
        "first": _epoch(snapshots[0]),
        "games": len(games),
        "players_now": sum(g["p"] or 0 for g in games),
        "players_before": sum(g["p24"] or 0 for g in games) if reference else None,
        "reviews_day": str(last_day) if last_day else None,
        "mover_floor": {"now": MOVER_MIN_NOW, "before": MOVER_MIN_BEFORE},
        "signal_defaults": {
            "window": defaults.window,
            "baseline_days": defaults.baseline_days,
            "min_players": defaults.min_players,
            "min_ratio": defaults.min_ratio,
            "smoothing": defaults.smoothing,
        },
        "series_days": SERIES_DAYS,
        "lists": {
            "rising": rank({g["id"]: series.get(g["id"], []) for g in games}, defaults, LIST_SIZE),
            "moving": top(movers, key=lambda g: g["d24"]),
            "most_played": top(with_players, key=lambda g: g["p"]),
            "new_releases": top(new_releases, key=lambda g: g["p"]),
        },
    }

    _write(out / "summary.json", summary)
    _write(out / "games.json", games)
    _write(
        out / "series.json", {str(k): v for k, v in series.items() if k in {g["id"] for g in games}}
    )

    history = con.sql("SELECT appid, ts, players FROM history ORDER BY appid, ts").fetchall()
    first_own = _epoch(snapshots[0])
    reviews = con.sql(
        "SELECT appid, dt, reviews_total, reviews_pct_positive FROM reviews ORDER BY appid, dt"
    ).fetchall()
    tags = {row[0]: (row[5].split("|") if row[5] else []) for row in catalog}
    per_game: dict[int, dict] = {
        g["id"]: g
        | {"tags": tags.get(g["id"], []), "own_from": first_own, "players": [], "reviews": []}
        for g in games
    }
    for appid, ts, players in history:
        if appid in per_game:
            per_game[appid]["players"].append([_epoch(ts), players])
    for appid, dt, total, pct in reviews:
        if appid in per_game:
            per_game[appid]["reviews"].append([str(dt), total, pct])
    # Games that left the catalog must not keep a stale page.
    for stale in (out / "games").glob("*.json") if (out / "games").exists() else []:
        if int(stale.stem) not in per_game:
            stale.unlink()
    for appid, data in per_game.items():
        _write(out / "games" / f"{appid}.json", data)

    export_reports(root / "data" / "reports", out / "reports")
    return summary


def export_reports(src: Path, out: Path) -> list[str]:
    """Copy the weekly reports and write reports/index.json (newest week first)."""
    weeks = sorted((p.stem for p in src.glob("*.json")), reverse=True) if src.exists() else []
    out.mkdir(parents=True, exist_ok=True)
    for week in weeks:
        _write(out / f"{week}.json", json.loads((src / f"{week}.json").read_text()))
    _write(out / "index.json", weeks)
    return weeks
