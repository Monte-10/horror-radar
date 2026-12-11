"""YouTube Data API v3: the most-viewed videos about a game from the last 7 days.

What the YouTube API Services Developer Policies mean for this module
(https://developers.google.com/youtube/terms/developer-policies):

- API data may be kept for at most 30 days (III.E.4). So nothing from here is ever committed
  to the repository: the daily workflow hands the result to the website as a workflow
  artifact that expires, and each run replaces the last.
- No derived metrics (III.E.4.h): no summed views, no video counts, no scores or channel
  rankings. We keep YouTube's own values for each video and show them as they are.
- The key is an API key in a repository secret, sent in a header, never in a URL.

Quota: a search costs 100 units and a videos.list call 1, out of 10,000 a day.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from horror_radar.http import Client, FetchError

API = "https://www.googleapis.com/youtube/v3"
GAMING_CATEGORY = "20"  # YouTube's own "Gaming" category id
SEARCH_COST = 100
VIDEOS_COST = 1
DAILY_QUOTA = 10_000
KEEP_PER_GAME = 8


class QuotaExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    channel: str
    channel_id: str
    published: str  # RFC 3339, as YouTube gives it
    views: int | None


def normalize(text: str) -> str:
    """Lowercase, no accents, no trademark signs, punctuation as spaces. Letters of any
    alphabet stay (Japanese and Chinese names must still match their titles)."""
    text = re.sub("[\u2122\u00ae\u00a9\u2120]", "", text)  # ™ ® © ℠ (NFKD makes ™ "TM")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[\W_]+", " ", text.lower())
    return " ".join(text.split())


def search_name(game: str) -> str:
    """The name people write in titles: the part before a subtitle (":", "|", " - ") when it
    has at least two words ("Secret Neighbor: Hello Neighbor Multiplayer" -> "Secret
    Neighbor"); one word alone ("Cronos: The New Dawn") would be too ambiguous."""
    base = re.split(r"\s*[:|]\s*|\s+[-–—]\s+", game, maxsplit=1)[0].strip()
    # Words by spaces: "Half-Life" is one word, and "Half-Life: Alyx" must stay whole.
    return base if base != game and len(base.split()) >= 2 else game


def mentions(title: str, game: str) -> bool:
    """Does the video title name the game? Whole words, ignoring case, accents and symbols.

    Search results are fuzzy (a search for "Scorn" also returns videos that only say "scorned"
    in the description), so a video counts only if its title has the game's name in it."""
    name = normalize(game)
    return bool(name) and f" {name} " in f" {normalize(title)} "


def longer_names(game: str, catalog: list[str]) -> list[str]:
    """Other catalog games whose name contains this one's ("Subnautica" -> "Subnautica 2",
    "Subnautica: Below Zero"). A title naming one of them is about that game, not this one."""
    name = normalize(search_name(game))
    if not name:
        return []
    out = []
    for other in catalog:
        n = normalize(other)
        if n != normalize(game) and n != name and f" {name} " in f" {n} ":
            out.append(other)
    return out


def _check(data: object) -> dict:
    if not isinstance(data, dict):
        raise FetchError("YouTube answered with something that is not a JSON object")
    if "error" in data:
        err = data["error"]
        reasons = {e.get("reason") for e in err.get("errors", [])}
        if reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
            raise QuotaExceeded(err.get("message", "quota exceeded"))
        raise FetchError(f"YouTube error {err.get('code')}: {sorted(reasons)} {err.get('message')}")
    return data


def recent_videos(
    client: Client,
    key: str,
    game: str,
    now: datetime,
    query: str | None = None,
    exclude: list[str] = (),
) -> list[Video]:
    """Most-viewed videos of the last 7 days whose title names the game, most viewed first.

    `query` overrides the search text for names too common to search alone (see
    config/youtube_queries.csv); the title must still name the game. Titles that name a game in
    `exclude` (see longer_names) are left out: "Subnautica 2" videos are not Subnautica's."""
    headers = {"X-Goog-Api-Key": key}
    name = search_name(game)
    found = _check(
        client.get_json(
            f"{API}/search",
            params={
                "part": "snippet",
                "q": query or f'"{name}"',
                "type": "video",
                "videoCategoryId": GAMING_CATEGORY,
                "publishedAfter": (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "order": "viewCount",
                "maxResults": 25,
            },
            accept=(200, 400, 403),
            headers=headers,
        )
    )
    snippets = {}
    for item in found.get("items", []):
        vid = item.get("id", {}).get("videoId")
        sn = dict(item.get("snippet", {}))
        sn["title"] = html.unescape(sn.get("title", ""))  # search titles come HTML-escaped
        sn["channelTitle"] = html.unescape(sn.get("channelTitle", ""))
        if (
            vid
            and mentions(sn["title"], name)
            and not any(
                mentions(sn["title"], search_name(o)) or mentions(sn["title"], o) for o in exclude
            )
        ):
            snippets[vid] = sn
    if not snippets:
        return []
    stats = _check(
        client.get_json(
            f"{API}/videos",
            params={"part": "statistics", "id": ",".join(snippets)},
            accept=(200, 400, 403),
            headers=headers,
        )
    )
    views = {
        item["id"]: int(item["statistics"]["viewCount"])
        for item in stats.get("items", [])
        if "viewCount" in item.get("statistics", {})
    }
    videos = [
        Video(
            id=vid,
            title=sn.get("title", ""),
            channel=sn.get("channelTitle", ""),
            channel_id=sn.get("channelId", ""),
            published=sn.get("publishedAt", ""),
            views=views.get(vid),
        )
        for vid, sn in snippets.items()
    ]
    videos.sort(key=lambda v: v.views or 0, reverse=True)
    return videos[:KEEP_PER_GAME]
