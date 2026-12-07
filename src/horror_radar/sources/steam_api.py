"""Steam Web API: current players per app. Works without a key.

Valve's Steam Web API terms allow 100,000 calls a day; four runs a day over a catalog of a
few thousand games stays far below that.
"""

from __future__ import annotations

from dataclasses import dataclass

PLAYERS_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"


@dataclass(frozen=True)
class PlayerCount:
    appid: int
    players: int | None  # None: Steam has no count for this app (result 42)
    error: str | None = None


def parse_players(appid: int, data: object) -> PlayerCount:
    resp = data.get("response") if isinstance(data, dict) else None
    if not isinstance(resp, dict):
        return PlayerCount(appid, None, "malformed response")
    if resp.get("result") == 1 and "player_count" in resp:
        return PlayerCount(appid, int(resp["player_count"]))
    return PlayerCount(appid, None, f"result={resp.get('result')}")


def fetch_players(client, appid: int) -> PlayerCount:
    try:
        data = client.get_json(PLAYERS_URL, params={"appid": appid}, accept=(200, 404))
    except Exception as e:  # one game failing must not sink the run
        return PlayerCount(appid, None, f"fetch: {e}")
    return parse_players(appid, data)
