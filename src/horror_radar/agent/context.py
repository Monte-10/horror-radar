"""What the tools read: the DuckDB views, the daily series and the newest YouTube results."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from horror_radar.db import connect
from horror_radar.site_export import SERIES_DAYS, daily_series
from horror_radar.sources.youtube import normalize

LIVE_YOUTUBE = "https://monte-10.github.io/horror-radar/data/youtube.json"


class ToolError(Exception):
    """Sent back to the model so it can fix its call."""


@dataclass
class Game:
    appid: int
    name: str
    release_date: str | None
    kind: str  # "established" or "new_release" (the catalog rule that let it in)
    tags: list[str]


@dataclass
class Context:
    """One per question. `youtube` is a URL (live, fetched when asked, never stored) or a path
    to a JSON file (the synthetic one the evals use)."""

    root: Path
    youtube: str = LIVE_YOUTUBE
    calls: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.con = connect(self.root)
        self.latest: datetime = self.con.sql("SELECT max(ts) FROM players").fetchall()[0][0]
        self.games: dict[int, Game] = {
            a: Game(a, n, str(rd) if rd else None, why, tags.split("|") if tags else [])
            for a, n, rd, why, tags in self.con.sql(
                "SELECT appid, name, release_date, reason, top_tags FROM catalog"
            ).fetchall()
        }
        self._series: dict[int, list[int | None]] | None = None
        self._youtube: dict | None = None

    # -- data -------------------------------------------------------------------------------
    @property
    def series(self) -> dict[int, list[int | None]]:
        """Highest players per 24-hour window, oldest first, for every catalog game."""
        if self._series is None:
            self._series = {
                a: d for a, d in daily_series(self.con, self.latest).items() if a in self.games
            }
        return self._series

    def day_label(self, index: int) -> str:
        """Date of the end of window `index` in a SERIES_DAYS-long series."""
        return f"{self.latest - timedelta(days=SERIES_DAYS - 1 - index):%Y-%m-%d}"

    def players_now(self) -> dict[int, int]:
        return dict(
            self.con.execute(
                "SELECT appid, players FROM players WHERE ts = ? AND players IS NOT NULL",
                [self.latest],
            ).fetchall()
        )

    def reviews(self, appid: int) -> list[tuple]:
        """(date, total, % positive, discount) per day, oldest first."""
        cols = {r[0] for r in self.con.sql("DESCRIBE reviews").fetchall()}
        disc = "discount" if "discount" in cols else "NULL"
        return self.con.execute(
            f"SELECT dt, reviews_total, reviews_pct_positive, {disc} FROM reviews "
            "WHERE appid = ? ORDER BY dt",
            [appid],
        ).fetchall()

    def youtube_data(self) -> dict | None:
        if self._youtube is None:
            if self.youtube.startswith("http"):
                try:
                    resp = httpx.get(self.youtube, timeout=20)
                except httpx.HTTPError as e:
                    raise ToolError(f"Could not fetch the YouTube results: {e}") from e
                self._youtube = resp.json() if resp.status_code == 200 else {}
            else:
                path = Path(self.youtube)
                self._youtube = json.loads(path.read_text()) if path.exists() else {}
        return self._youtube or None

    # -- names ------------------------------------------------------------------------------
    def find(self, name: str) -> Game:
        """The catalog game a name refers to, or a ToolError listing the candidates."""
        if isinstance(name, int) or str(name).isdigit():
            game = self.games.get(int(name))
            if game:
                return game
            raise ToolError(f"No catalog game has appid {name}.")
        matches = self.search(name, limit=6)
        if not matches:
            raise ToolError(f"No catalog game matches '{name}'. Try find_game with part of it.")
        exact = [g for g in matches if normalize(g.name) == normalize(name)]
        if len(exact) == 1 or len(matches) == 1:
            return (exact or matches)[0]
        options = "; ".join(f"{g.name} (appid {g.appid})" for g in matches)
        raise ToolError(f"'{name}' matches several games: {options}. Call again with one of them.")

    def search(self, name: str, limit: int = 8) -> list[Game]:
        q = normalize(str(name))
        if not q:
            return []
        by_norm = {g.appid: normalize(g.name) for g in self.games.values()}
        exact = [a for a, n in by_norm.items() if n == q]
        starts = [a for a, n in by_norm.items() if n.startswith(q) and a not in exact]
        within = [a for a, n in by_norm.items() if f" {q} " in f" {n} " and a not in exact + starts]
        found = exact + sorted(starts, key=lambda a: len(by_norm[a])) + within
        if not found:
            close = difflib.get_close_matches(q, list(by_norm.values()), n=limit, cutoff=0.75)
            found = [a for a, n in by_norm.items() if n in close]
        return [self.games[a] for a in found[:limit]]
