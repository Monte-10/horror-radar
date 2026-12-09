"""Steam store search: every game carrying the Horror tag, with its top tags and review count.

The JSON flavour of the search (`json=1`) returns names only. The `infinite=1` flavour returns
the same HTML rows the store renders, and each row carries the appid and its 7 most-voted tags
in vote order, which is what the catalog rules need.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from html.parser import HTMLParser

SEARCH_URL = "https://store.steampowered.com/search/results/"
HORROR_TAG = 1667
GAMES_ONLY = 998  # store category "Games": leaves out DLC, soundtracks, demos, videos, software
PAGE_SIZE = 100

_REVIEWS_RE = re.compile(r"(\d+)% of the ([\d,]+) user reviews")
IMAGE_BASE = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/"


def image_path(src: str) -> str:
    """Keep the part after IMAGE_BASE, without the cache-busting query string."""
    src = src.split("?", 1)[0]
    return src[len(IMAGE_BASE) :] if src.startswith(IMAGE_BASE) else ""


def _int_list(raw: str) -> tuple[int, ...]:
    try:
        return tuple(int(t) for t in json.loads(raw))
    except (ValueError, TypeError):
        return ()


@dataclass(frozen=True)
class StoreRow:
    appid: int
    name: str
    item_type: str  # "App", "Sub" or "Bundle", from data-ds-itemkey
    tag_ids: tuple[int, ...]
    released_text: str
    release_date: date | None
    reviews_total: int | None
    reviews_pct_positive: int | None
    content_descriptors: tuple[int, ...] = ()  # Steam mature-content descriptor ids
    image: str = ""  # capsule art path under IMAGE_BASE (new games only have hashed paths)
    discount: int = 0  # % off the regular price today (0: full price or free)


def search_params(start: int, count: int = PAGE_SIZE) -> dict:
    return {
        "tags": HORROR_TAG,
        "category1": GAMES_ONLY,
        "infinite": 1,
        "start": start,
        "count": count,
        "sort_by": "Name_ASC",  # a stable order: relevance reshuffles between pages
        "ignore_preferences": 1,
        "cc": "us",
        "l": "english",
    }


def parse_release_date(text: str) -> date | None:
    """Store dates look like '14 Jun, 2016' or 'Jun 14, 2016'; anything else is unreleased."""
    text = text.strip()
    for fmt in ("%d %b, %Y", "%b %d, %Y", "%d %B, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_reviews(tooltip: str) -> tuple[int | None, int | None]:
    m = _REVIEWS_RE.search(html.unescape(tooltip))
    if not m:
        return None, None
    return int(m.group(2).replace(",", "")), int(m.group(1))


class _RowParser(HTMLParser):
    """Collects one dict per <a class="search_result_row"> with the fields we need."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []
        self._row: dict | None = None
        self._capture: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "search_result_row" in cls:
            self._row = {
                "appid": a.get("data-ds-appid"),
                "itemkey": a.get("data-ds-itemkey") or "",
                "tagids": a.get("data-ds-tagids") or "[]",
                "descids": a.get("data-ds-descids") or "[]",
                "img": "",
                "title": "",
                "released": "",
                "tooltip": "",
                "discount": "",
            }
            self.rows.append(self._row)
            return
        if self._row is None:
            return
        if tag == "span" and "title" in cls.split():
            self._capture = "title"
        elif tag == "div" and "search_released" in cls:
            self._capture = "released"
        elif tag == "img" and not self._row["img"]:
            self._row["img"] = a.get("src") or ""
        elif tag == "div" and "search_discount_block" in cls:
            self._row["discount"] = a.get("data-discount") or ""
        elif tag == "span" and "search_review_summary" in cls:
            self._row["tooltip"] = a.get("data-tooltip-html") or ""

    def handle_endtag(self, tag):
        if tag in ("span", "div"):
            self._capture = None
        elif tag == "a":
            self._row = None
            self._capture = None

    def handle_data(self, data):
        if self._row is not None and self._capture:
            self._row[self._capture] += data


def parse_results_html(results_html: str) -> list[StoreRow]:
    p = _RowParser()
    p.feed(results_html)
    out: list[StoreRow] = []
    for r in p.rows:
        item_type = r["itemkey"].split("_", 1)[0] or "App"
        # Bundles and packages carry a comma-separated list of appids; they are not one game.
        if not r["appid"] or not r["appid"].isdigit():
            item_type = item_type if item_type != "App" else "Sub"
            appid = 0
        else:
            appid = int(r["appid"])
        tag_ids = _int_list(r["tagids"])
        released = " ".join(r["released"].split())
        total, pct = parse_reviews(r["tooltip"])
        out.append(
            StoreRow(
                appid=appid,
                name=" ".join(r["title"].split()),
                item_type=item_type,
                tag_ids=tag_ids,
                released_text=released,
                release_date=parse_release_date(released),
                reviews_total=total,
                reviews_pct_positive=pct,
                content_descriptors=_int_list(r["descids"]),
                image=image_path(r["img"]),
                discount=int(r["discount"]) if r["discount"].isdigit() else 0,
            )
        )
    return out


def crawl(client, max_pages: int | None = None, log=print) -> Iterator[StoreRow]:
    """Walk the Horror search page by page until the store runs out of results."""
    start, total, page = 0, None, 0
    while total is None or start < total:
        if max_pages is not None and page >= max_pages:
            return
        data = client.get_json(SEARCH_URL, params=search_params(start))
        if not isinstance(data, dict) or not data.get("success"):
            raise RuntimeError(f"store search failed at start={start}: {str(data)[:200]}")
        total = int(data.get("total_count") or 0)
        rows = parse_results_html(data.get("results_html") or "")
        if not rows:
            return
        yield from rows
        start += len(rows)
        page += 1
        if page % 25 == 0:
            log(f"  store search: {start}/{total}")
