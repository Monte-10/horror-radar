"""Turns raw source rows into the list of horror games we track, with a reason for each call.

Everything here is pure (no network, no clock) so the rules can be tested on fixtures.
The order of the checks in `decide` is the documented order in docs/catalog-rules.md.
"""

from __future__ import annotations

import csv
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from horror_radar.sources.steam_store import StoreRow
from horror_radar.sources.steamspy import SpyRow


@dataclass(frozen=True)
class Rules:
    horror_tag_ids: tuple[int, ...]
    max_horror_rank: int
    min_reviews: int
    new_release_days: int
    name_deny_patterns: tuple[re.Pattern, ...] = field(default_factory=tuple)
    steamspy_tags: tuple[str, ...] = ("Horror",)
    adult_tag_ids: tuple[int, ...] = ()
    adult_descriptor_ids: tuple[int, ...] = ()

    @classmethod
    def load(cls, path: Path) -> Rules:
        raw = tomllib.loads(path.read_text())
        return cls(
            horror_tag_ids=tuple(raw["horror_tag_ids"]),
            max_horror_rank=int(raw["max_horror_rank"]),
            min_reviews=int(raw["min_reviews"]),
            new_release_days=int(raw["new_release_days"]),
            name_deny_patterns=tuple(re.compile(p, re.I) for p in raw["name_deny_patterns"]),
            steamspy_tags=tuple(raw.get("steamspy_tags", ["Horror"])),
            adult_tag_ids=tuple(raw.get("adult_tag_ids", [])),
            adult_descriptor_ids=tuple(raw.get("adult_descriptor_ids", [])),
        )


def load_id_list(path: Path) -> dict[int, dict]:
    """allowlist.csv / denylist.csv: one row per appid, the other columns are notes."""
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {int(r["appid"]): r for r in csv.DictReader(f) if r.get("appid", "").strip()}


@dataclass(frozen=True)
class Decision:
    appid: int
    name: str
    included: bool
    reason: str
    horror_rank: int | None
    horror_tag: int | None
    top_tags: tuple[int, ...]
    release_date: date | None
    reviews_total: int | None
    reviews_pct_positive: int | None
    in_steamspy: bool
    image: str = ""
    discount: int = 0


def horror_rank(
    tag_ids: tuple[int, ...], horror_ids: tuple[int, ...]
) -> tuple[int | None, int | None]:
    """1-based position of the best-ranked horror tag among the game's top tags."""
    for i, t in enumerate(tag_ids, start=1):
        if t in horror_ids:
            return i, t
    return None, None


def decide(
    row: StoreRow,
    rules: Rules,
    allow: dict[int, dict],
    deny: dict[int, dict],
    today: date,
    in_steamspy: bool = False,
) -> Decision:
    rank, tag = horror_rank(row.tag_ids, rules.horror_tag_ids)

    def verdict(included: bool, reason: str) -> Decision:
        return Decision(
            appid=row.appid,
            name=row.name,
            included=included,
            reason=reason,
            horror_rank=rank,
            horror_tag=tag,
            top_tags=row.tag_ids,
            release_date=row.release_date,
            reviews_total=row.reviews_total,
            reviews_pct_positive=row.reviews_pct_positive,
            in_steamspy=in_steamspy,
            image=row.image,
            discount=row.discount,
        )

    if row.appid in deny:
        return verdict(False, "denylist")
    if row.appid in allow:
        return verdict(True, "allowlist")
    if row.item_type != "App" or row.appid <= 0:
        return verdict(False, "not_a_single_game")
    if any(p.search(row.name) for p in rules.name_deny_patterns):
        return verdict(False, "non_game_name")
    if any(t in rules.adult_tag_ids for t in row.tag_ids) or any(
        d in rules.adult_descriptor_ids for d in row.content_descriptors
    ):
        return verdict(False, "adult_content")
    if rank is None or rank > rules.max_horror_rank:
        return verdict(False, "horror_marginal")
    if row.release_date is None or row.release_date > today:
        return verdict(False, "unreleased")
    if (row.reviews_total or 0) >= rules.min_reviews:
        return verdict(True, "established")
    if (today - row.release_date) <= timedelta(days=rules.new_release_days):
        return verdict(True, "new_release")
    return verdict(False, "below_size_floor")


@dataclass
class CatalogResult:
    included: list[Decision]
    excluded: list[Decision]
    reasons: Counter
    store_rows: int
    store_unique: int
    duplicates: int
    steamspy_rows: int
    steamspy_not_in_store: list[SpyRow]
    steamspy_included: int
    allowlist_missing: list[int]


def build_catalog(
    store_rows: list[StoreRow],
    spy_rows: list[SpyRow],
    rules: Rules,
    allow: dict[int, dict],
    deny: dict[int, dict],
    today: date,
) -> CatalogResult:
    spy_ids = {s.appid for s in spy_rows}
    seen: dict[int, StoreRow] = {}
    duplicates = 0
    others: list[StoreRow] = []  # bundles/packages have no single appid
    for r in store_rows:
        if r.appid <= 0:
            others.append(r)
        elif r.appid in seen:
            duplicates += 1  # the store can repeat a row across pages while it reorders
        else:
            seen[r.appid] = r

    decisions = [
        decide(r, rules, allow, deny, today, in_steamspy=r.appid in spy_ids)
        for r in [*seen.values(), *others]
    ]
    # An allowlisted game the store search did not return is still tracked: players only
    # need the appid. It is also reported, so a typo in the list does not go unnoticed.
    allowlist_missing = sorted(a for a in allow if a not in seen and a not in deny)
    for appid in allowlist_missing:
        decisions.append(
            Decision(
                appid=appid,
                name=allow[appid].get("name", ""),
                included=True,
                reason="allowlist",
                horror_rank=None,
                horror_tag=None,
                top_tags=(),
                release_date=None,
                reviews_total=None,
                reviews_pct_positive=None,
                in_steamspy=appid in spy_ids,
            )
        )
    included = sorted((d for d in decisions if d.included), key=lambda d: d.appid)
    excluded = [d for d in decisions if not d.included]
    reasons = Counter(d.reason for d in decisions)

    # SteamSpy files these under Horror but the store search does not: the store's tags win.
    not_in_store = [s for s in spy_rows if s.appid not in seen]
    reasons["steamspy_only"] = len(not_in_store)

    return CatalogResult(
        included=included,
        excluded=excluded,
        reasons=reasons,
        store_rows=len(store_rows),
        store_unique=len(seen),
        duplicates=duplicates,
        steamspy_rows=len(spy_rows),
        steamspy_not_in_store=not_in_store,
        steamspy_included=sum(1 for d in included if d.in_steamspy),
        allowlist_missing=allowlist_missing,
    )
