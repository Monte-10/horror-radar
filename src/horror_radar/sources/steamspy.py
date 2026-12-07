"""SteamSpy (https://steamspy.com/api.php): a second opinion on which games are horror.

The tag endpoint returns the games SteamSpy files under Horror with owners estimates and
all-language review totals. It is noisy (huge games that a few players tagged Horror come
first), so it never adds a game on its own: the store's tag ranking decides.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

API_URL = "https://steamspy.com/api.php"


@dataclass(frozen=True)
class SpyRow:
    appid: int
    name: str
    owners: str
    positive: int
    negative: int
    ccu: int


def parse_tag_response(data: object) -> list[SpyRow]:
    if not isinstance(data, dict):
        raise ValueError(f"unexpected SteamSpy payload: {type(data).__name__}")
    out = []
    for key, v in data.items():
        if not isinstance(v, dict) or not str(key).isdigit():
            continue
        out.append(
            SpyRow(
                appid=int(key),
                name=str(v.get("name") or ""),
                owners=str(v.get("owners") or ""),
                positive=int(v.get("positive") or 0),
                negative=int(v.get("negative") or 0),
                ccu=int(v.get("ccu") or 0),
            )
        )
    return out


def fetch_tag(client, tag: str = "Horror", attempts: int = 2, wait: float = 65.0) -> list[SpyRow]:
    """SteamSpy sometimes answers the tag request with {} (HTTP 200), seemingly when throttled
    or rebuilding its cache. That is not "no horror games": wait a minute and ask once more."""
    for attempt in range(attempts):
        data = client.get_json(API_URL, params={"request": "tag", "tag": tag})
        rows = parse_tag_response(data)
        if rows:
            return rows
        if attempt + 1 < attempts:
            time.sleep(wait)
    raise ValueError(f"SteamSpy returned no games for tag {tag!r} after {attempts} attempts")


def fetch_tags(client, tags: list[str], log=print) -> list[SpyRow]:
    """Union of several tags. One tag answering {} is common (on 2026-12-07 "Horror" did while
    "Survival Horror" did not), so only all of them failing counts as SteamSpy being down."""
    merged: dict[int, SpyRow] = {}
    failures = []
    for i, tag in enumerate(tags):
        try:
            rows = fetch_tag(client, tag, attempts=1 if i else 2)
        except Exception as e:
            failures.append(f"{tag}: {e}")
            continue
        log(f"steamspy: {len(rows)} games tagged {tag}")
        for r in rows:
            merged.setdefault(r.appid, r)
    for f in failures:
        log(f"warning: steamspy {f}")
    if not merged:
        raise ValueError("SteamSpy returned no games for any horror tag")
    return list(merged.values())
