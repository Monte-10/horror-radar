from datetime import date
from pathlib import Path

import pytest

from horror_radar.catalog import Rules, build_catalog, decide, horror_rank
from horror_radar.sources.steam_store import StoreRow
from horror_radar.sources.steamspy import SpyRow

ROOT = Path(__file__).parent.parent
TODAY = date(2026, 12, 7)
HORROR, PSYCH, SURVIVAL, ACTION, COOP, SHOOTER = 1667, 1721, 3978, 19, 3843, 1774


@pytest.fixture
def rules():
    return Rules.load(ROOT / "config" / "catalog.toml")


def row(
    appid=1,
    name="Some Game",
    tags=(HORROR, ACTION),
    released=date(2020, 1, 1),
    reviews=500,
    item_type="App",
    descriptors=(),
):
    return StoreRow(appid, name, item_type, tuple(tags), "", released, reviews, 90, descriptors)


def test_rules_file_loads(rules):
    assert HORROR in rules.horror_tag_ids
    assert rules.max_horror_rank >= 1


def test_horror_rank_uses_best_horror_tag():
    assert horror_rank((ACTION, PSYCH, HORROR), (HORROR, PSYCH)) == (2, PSYCH)
    assert horror_rank((ACTION, COOP), (HORROR,)) == (None, None)


def test_established_horror_game_is_in(rules):
    d = decide(row(), rules, {}, {}, TODAY)
    assert (d.included, d.reason, d.horror_rank) == (True, "established", 1)


def test_horror_low_in_the_tags_is_marginal(rules):
    # PUBG-like: tagged Horror by some players, but horror is not what the game is.
    tags = (SHOOTER, ACTION, COOP, 1, 2, 3, HORROR)
    d = decide(row(tags=tags, reviews=2_000_000), rules, {}, {}, TODAY)
    assert (d.included, d.reason, d.horror_rank) == (False, "horror_marginal", 7)


def test_horror_missing_from_top_tags_is_marginal(rules):
    d = decide(row(tags=(SHOOTER, ACTION)), rules, {}, {}, TODAY)
    assert (d.included, d.reason) == (False, "horror_marginal")


def test_rank_at_the_limit_is_in(rules):
    tags = (ACTION,) * (rules.max_horror_rank - 1) + (SURVIVAL,)
    assert decide(row(tags=tags), rules, {}, {}, TODAY).included


@pytest.mark.parametrize(
    "name",
    [
        "Scary Game Demo",
        "Scary Game Playtest",
        "Scary Game Soundtrack",
        "Scary Game OST",
        "Scary Game - Season Pass",
        "Scary Game Dedicated Server",
    ],
)
def test_non_game_names_are_out(rules, name):
    assert decide(row(name=name), rules, {}, {}, TODAY).reason == "non_game_name"


@pytest.mark.parametrize("name", ["Demonologist", "Ghost Watchers", "The Lost Prologue"])
def test_name_patterns_do_not_catch_real_games(rules, name):
    assert decide(row(name=name), rules, {}, {}, TODAY).included


def test_bundles_are_out(rules):
    d = decide(row(appid=0, item_type="Bundle"), rules, {}, {}, TODAY)
    assert d.reason == "not_a_single_game"


def test_unreleased_is_out(rules):
    assert decide(row(released=None), rules, {}, {}, TODAY).reason == "unreleased"
    assert decide(row(released=date(2027, 3, 1)), rules, {}, {}, TODAY).reason == "unreleased"


def test_small_old_game_is_below_floor(rules):
    d = decide(row(reviews=rules.min_reviews - 1), rules, {}, {}, TODAY)
    assert d.reason == "below_size_floor"
    assert decide(row(reviews=None), rules, {}, {}, TODAY).reason == "below_size_floor"


def test_small_new_release_is_in(rules):
    released = date(2026, 12, 1)
    d = decide(row(reviews=3, released=released), rules, {}, {}, TODAY)
    assert (d.included, d.reason) == (True, "new_release")


def test_new_release_window_edge(rules):
    from datetime import timedelta

    edge = TODAY - timedelta(days=rules.new_release_days)
    assert decide(row(reviews=0, released=edge), rules, {}, {}, TODAY).included
    older = edge - timedelta(days=1)
    assert not decide(row(reviews=0, released=older), rules, {}, {}, TODAY).included


def test_lists_win_over_rules(rules):
    marginal = row(appid=5, tags=(ACTION,))
    assert decide(marginal, rules, {5: {}}, {}, TODAY).reason == "allowlist"
    assert decide(row(appid=5), rules, {5: {}}, {5: {}}, TODAY).reason == "denylist"


def test_build_catalog_cross_checks_steamspy(rules):
    store = [
        row(appid=10),
        row(appid=10),  # repeated across pages
        row(appid=20, tags=(SHOOTER, ACTION)),
        row(appid=0, item_type="Sub"),
    ]
    spy = [
        SpyRow(10, "In both", "", 1, 1, 1),
        SpyRow(20, "Spy says horror, store disagrees", "", 1, 1, 1),
        SpyRow(30, "Spy only", "", 1, 1, 1),
    ]
    res = build_catalog(store, spy, rules, allow={99: {"name": "Pinned"}}, deny={}, today=TODAY)

    assert [d.appid for d in res.included] == [10, 99]
    assert res.included[0].in_steamspy
    assert res.duplicates == 1
    assert res.store_unique == 2
    assert res.reasons["horror_marginal"] == 1
    assert res.reasons["not_a_single_game"] == 1
    assert [s.appid for s in res.steamspy_not_in_store] == [30]
    assert res.allowlist_missing == [99]


HENTAI, SEXUAL_CONTENT = 9130, 12095


def test_adult_games_are_out(rules):
    d = decide(row(tags=(HORROR, ACTION, HENTAI)), rules, {}, {}, TODAY)
    assert (d.included, d.reason) == (False, "adult_content")
    d = decide(row(descriptors=(3, 5)), rules, {}, {}, TODAY)
    assert d.reason == "adult_content"


def test_sexual_content_tag_alone_does_not_exclude(rules):
    # DEVOUR, a co-op horror hit, has "Sexual Content" among its top 7 community tags.
    devour = row(tags=(HORROR, COOP, SURVIVAL, SEXUAL_CONTENT), descriptors=(2, 5))
    assert decide(devour, rules, {}, {}, TODAY).included
