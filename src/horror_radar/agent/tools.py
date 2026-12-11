"""The agent's tools: plain functions over the radar's data, each returning a small JSON-able dict.

Every result carries `notes` that say what its figures mean, so the model labels them right
(the take-off ratio is not a growth percentage; a daily peak is not an average).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from horror_radar.agent.context import Context, Game, ToolError
from horror_radar.signal import Params, evaluate

MAX_LIST = 25

SIGNAL_NOTE = (
    "ratio = (mean daily peak players over the last `window` days + 10) / (same weekdays in the "
    "2 weeks before + 10). x2 means about twice the game's own normal. recent and baseline are "
    "daily peak players. young = fewer than 3 days to compare with, a shaky comparison."
)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[Context, dict], dict]

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _int(args: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int(args.get(key, default))
    except (TypeError, ValueError) as e:
        raise ToolError(f"{key} must be a whole number") from e
    return max(lo, min(hi, value))


def _game_row(ctx: Context, g: Game) -> dict:
    return {"name": g.name, "appid": g.appid, "release_date": g.release_date, "kind": g.kind}


def _discount(ctx: Context, appid: int) -> int | None:
    rows = ctx.reviews(appid)
    return (rows[-1][3] or None) if rows else None


# -- find_game -----------------------------------------------------------------------------
def find_game(ctx: Context, args: dict) -> dict:
    name = str(args.get("name", "")).strip()
    if not name:
        raise ToolError("Give part of the game's name.")
    found = ctx.search(name)
    return {
        "matches": [_game_row(ctx, g) for g in found],
        "notes": "No match means the game is not in the catalog (or the name is spelled very "
        "differently)."
        if not found
        else "Use the exact name or appid in the other tools.",
    }


# -- top_rising ----------------------------------------------------------------------------
def top_rising(ctx: Context, args: dict) -> dict:
    p = Params(
        window=_int(args, "window", 3, 1, 7),
        min_players=_int(args, "min_players", 50, 0, 1_000_000),
        min_ratio=float(args.get("min_ratio", 1.5)),
    )
    only_new = bool(args.get("only_new", False))
    limit = _int(args, "limit", 10, 1, MAX_LIST)
    rows = []
    for appid, days in ctx.series.items():
        g = ctx.games[appid]
        if only_new and g.kind != "new_release":
            continue
        r = evaluate(days, p)
        if r and r.passes(p):
            rows.append((r, g))
    rows.sort(key=lambda x: (x[0].ratio, x[0].recent), reverse=True)
    games = []
    for rank, (r, g) in enumerate(rows[:limit], 1):
        row = {
            "rank": rank,
            **_game_row(ctx, g),
            "ratio": round(r.ratio, 2),
            "recent": round(r.recent),
            "baseline": round(r.baseline),
            "young": r.young,
        }
        disc = _discount(ctx, g.appid)
        if disc:
            row["discount_pct"] = disc
        games.append(row)
    notes = [SIGNAL_NOTE, f"Data up to {ctx.latest:%Y-%m-%d %H:%M} UTC."]
    if any("discount_pct" in g for g in games):
        notes.append("discount_pct: on sale in the store; the jump may come from the discount.")
    return {
        "filter": {
            "window_days": p.window,
            "min_players": p.min_players,
            "min_ratio": p.min_ratio,
            "only_new": only_new,
        },
        "passing": len(rows),
        "games": games,
        "notes": " ".join(notes),
    }


# -- most_played ---------------------------------------------------------------------------
def most_played(ctx: Context, args: dict) -> dict:
    only_new = bool(args.get("only_new", False))
    limit = _int(args, "limit", 10, 1, MAX_LIST)
    now = ctx.players_now()
    ranked = sorted(
        (a for a in now if a in ctx.games and (not only_new or ctx.games[a].kind == "new_release")),
        key=lambda a: now[a],
        reverse=True,
    )
    return {
        "snapshot": f"{ctx.latest:%Y-%m-%d %H:%M} UTC",
        "games": [
            {"rank": i, **_game_row(ctx, ctx.games[a]), "players_now": now[a]}
            for i, a in enumerate(ranked[:limit], 1)
        ],
        "notes": "players_now: concurrent players in the latest snapshot (one count, not a "
        "daily peak). new_release = released in the last 60 days.",
    }


# -- game_details --------------------------------------------------------------------------
def _details(ctx: Context, g: Game) -> dict:
    days = ctx.series.get(g.appid, [])
    r = evaluate(days, Params()) if days else None
    reviews = ctx.reviews(g.appid)
    last14 = [
        {"day": ctx.day_label(i), "peak_players": v}
        for i, v in enumerate(days)
        if i >= len(days) - 14 and v is not None
    ]
    out = {
        **_game_row(ctx, g),
        "tags": g.tags,
        "players_now": ctx.players_now().get(g.appid),
        "daily_peaks_last_14_days": last14,
        "signal": (
            {
                "ratio": round(r.ratio, 2),
                "recent": round(r.recent),
                "baseline": round(r.baseline),
                "young": r.young,
                "passes_default_filter": r.passes(Params()),
                "default_filter": {
                    "min_ratio": Params().min_ratio,
                    "min_players": Params().min_players,
                },
            }
            if r
            else None
        ),
    }
    if reviews:
        dt, total, pct, disc = reviews[-1]
        week = [row for row in reviews if (dt - row[0]).days >= 7]
        out["reviews"] = {
            "date": str(dt),
            "total": total,
            "pct_positive": pct,
            "added_last_7_days": total - week[-1][1] if week and total and week[-1][1] else None,
        }
        if disc:
            out["discount_pct"] = disc
    return out


def game_details(ctx: Context, args: dict) -> dict:
    g = ctx.find(args.get("game", ""))
    out = _details(ctx, g)
    out["notes"] = (
        f"{SIGNAL_NOTE} daily peak = highest players seen in each 24-hour window (snapshots "
        "every ~6 h, so real peaks can be higher). Review counts are the store's English-language "
        f"view, not all languages. Data up to {ctx.latest:%Y-%m-%d %H:%M} UTC."
    )
    return out


# -- compare -------------------------------------------------------------------------------
def compare(ctx: Context, args: dict) -> dict:
    names = args.get("games") or []
    if isinstance(names, str):
        names = [n.strip() for n in names.split(",")]
    if not 2 <= len(names) <= 6:
        raise ToolError("Give between 2 and 6 games.")
    rows = []
    for name in names:
        d = _details(ctx, ctx.find(name))
        s = d.get("signal") or {}
        rows.append(
            {
                "name": d["name"],
                "appid": d["appid"],
                "kind": d["kind"],
                "release_date": d["release_date"],
                "players_now": d["players_now"],
                "ratio": s.get("ratio"),
                "recent": s.get("recent"),
                "baseline": s.get("baseline"),
                "reviews_total": (d.get("reviews") or {}).get("total"),
                "reviews_pct_positive": (d.get("reviews") or {}).get("pct_positive"),
                "discount_pct": d.get("discount_pct"),
            }
        )
    return {"games": rows, "notes": SIGNAL_NOTE}


# -- coverage ------------------------------------------------------------------------------
def coverage(ctx: Context, args: dict) -> dict:
    g = ctx.find(args.get("game", ""))
    yt = ctx.youtube_data()
    if not yt:
        return {"game": g.name, "available": False, "notes": "No YouTube results available."}
    if g.appid not in yt.get("searched", []):
        return {
            "game": g.name,
            "searched": False,
            "notes": "YouTube is searched daily only for the games taking off and the most-played "
            "new releases; this game was not searched.",
        }
    videos = yt.get("games", {}).get(str(g.appid), [])
    return {
        "game": g.name,
        "searched": True,
        "fetched": yt.get("fetched"),
        "videos": [
            {
                "title": v["t"],
                "channel": v["ch"],
                "published": v["pub"][:10],
                "views": v["v"],
                "url": f"https://www.youtube.com/watch?v={v['id']}",
            }
            for v in videos
        ],
        "notes": f"The most-viewed videos of the last {yt.get('days', 7)} days whose title names "
        "the game, with YouTube's own view counts. Quote them per video; do not add views up or "
        "score channels (YouTube's API policies forbid derived metrics). No videos means YouTube "
        "returned none with the name in the title.",
    }


GAME = {"type": "string", "description": "Game name (or appid) as in the catalog"}
TOOLS = [
    Tool(
        "find_game",
        "Look up catalog games by (part of) their name. Use it when unsure of the exact name.",
        {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
        find_game,
    ),
    Tool(
        "top_rising",
        "Games taking off: played much more than their own normal (same weekdays, 2 weeks "
        "before). Defaults: 3-day window, at least 50 players, ratio at least 1.5.",
        {
            "type": "object",
            "properties": {
                "window": {"type": "integer", "enum": [1, 3, 7], "description": "days compared"},
                "min_players": {"type": "integer", "description": "minimum daily peak players"},
                "min_ratio": {"type": "number", "description": "minimum ratio, e.g. 2"},
                "only_new": {"type": "boolean", "description": "only released in last 60 days"},
                "limit": {"type": "integer", "description": "how many games, up to 25"},
            },
        },
        top_rising,
    ),
    Tool(
        "most_played",
        "Ranking of the games with the most concurrent players in the latest snapshot. To compare "
        "games you can name, use compare instead.",
        {
            "type": "object",
            "properties": {
                "only_new": {"type": "boolean", "description": "only released in last 60 days"},
                "limit": {"type": "integer", "description": "how many games, up to 25"},
            },
        },
        most_played,
    ),
    Tool(
        "game_details",
        "One game: release date, tags, players now, daily peaks of the last 14 days, take-off "
        "signal, reviews and discount.",
        {"type": "object", "properties": {"game": GAME}, "required": ["game"]},
        game_details,
    ),
    Tool(
        "compare",
        "Compare 2 to 6 named games side by side: players now, take-off signal, reviews, discount. "
        "Use it whenever a question names two or more games.",
        {
            "type": "object",
            "properties": {"games": {"type": "array", "items": GAME, "minItems": 2}},
            "required": ["games"],
        },
        compare,
    ),
    Tool(
        "coverage",
        "YouTube coverage of one game: its most-viewed videos of the last 7 days, as YouTube "
        "gives them.",
        {"type": "object", "properties": {"game": GAME}, "required": ["game"]},
        coverage,
    ),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def call_tool(ctx: Context, name: str, args: dict) -> dict:
    """Any failure goes back to the model as {'error': ...} so it can fix its call."""
    if "_invalid_json" in args:
        return {"error": "The arguments were not valid JSON. Try again."}
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        return {"error": f"Tool '{name}' does not exist. Use one of: {', '.join(TOOLS_BY_NAME)}"}
    try:
        result = tool.handler(ctx, args)
    except ToolError as e:
        result = {"error": str(e)}
    except Exception as e:  # noqa: BLE001 -- any failure goes back to the model as text
        result = {"error": f"{type(e).__name__}: {e}"}
    ctx.calls.append({"tool": name, "args": args, "error": result.get("error")})
    return result
