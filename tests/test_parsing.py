from datetime import date
from pathlib import Path

import pytest

from horror_radar.sources import steam_api, steam_store, steamspy

FIXTURES = Path(__file__).parent / "fixtures"


def test_parses_real_store_rows():
    rows = steam_store.parse_results_html((FIXTURES / "store_search_rows.html").read_text())
    assert [r.appid for r in rows] == [381210, 2947440]
    dbd = rows[0]
    assert dbd.name == "Dead by Daylight"
    assert dbd.item_type == "App"
    assert dbd.tag_ids[0] == 1667
    assert len(dbd.tag_ids) == 7
    assert dbd.release_date == date(2016, 6, 14)
    assert (dbd.reviews_total, dbd.reviews_pct_positive) == (267142, 79)
    assert dbd.content_descriptors == (2, 5)
    assert dbd.image.startswith("381210/") and dbd.image.endswith(".jpg")
    assert [r.discount for r in rows] == [60, 72]


def test_image_path_strips_host_and_query():
    src = steam_store.IMAGE_BASE + "42/abc/capsule_231x87.jpg?t=123"
    assert steam_store.image_path(src) == "42/abc/capsule_231x87.jpg"
    assert steam_store.image_path("https://elsewhere/x.jpg") == ""


SYNTHETIC = """
<a href="x" data-ds-appid="111" data-ds-itemkey="App_111" data-ds-tagids="[1667,19]"
   class="search_result_row">
  <span class="title">Tiny &amp; Scary</span>
  <div class="search_released responsive_secondrow"> Coming soon </div>
  <div class="search_reviewscore responsive_secondrow"></div>
</a>
<a href="y" data-ds-appid="222,333" data-ds-itemkey="Bundle_999" data-ds-tagids="[1667]"
   class="search_result_row">
  <span class="title">Horror Pack</span>
  <div class="search_released">1 Jan, 2024</div>
</a>
<a href="z" data-ds-appid="444" data-ds-itemkey="App_444" data-ds-tagids="not json"
   class="search_result_row">
  <span class="title">Jan Date</span>
  <div class="search_released">Jan 5, 2025</div>
  <span class="search_review_summary mixed"
        data-tooltip-html="Mixed&lt;br&gt;55% of the 1,203 user reviews are positive."></span>
</a>
"""


def test_parses_edge_cases():
    unreleased, bundle, odd = steam_store.parse_results_html(SYNTHETIC)

    assert unreleased.name == "Tiny & Scary"
    assert unreleased.release_date is None
    assert unreleased.released_text == "Coming soon"
    assert unreleased.reviews_total is None

    assert bundle.item_type == "Bundle"
    assert bundle.appid == 0

    assert odd.tag_ids == ()
    assert odd.release_date == date(2025, 1, 5)
    assert (odd.reviews_total, odd.reviews_pct_positive) == (1203, 55)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("14 Jun, 2016", date(2016, 6, 14)),
        ("Jun 14, 2016", date(2016, 6, 14)),
        ("Q1 2027", None),
        ("To be announced", None),
        ("", None),
    ],
)
def test_release_dates(text, expected):
    assert steam_store.parse_release_date(text) == expected


def test_search_asks_for_games_with_the_horror_tag():
    params = steam_store.search_params(200)
    assert params["tags"] == 1667
    assert params["category1"] == 998
    assert params["start"] == 200


def test_steamspy_tag_payload():
    rows = steamspy.parse_tag_response(
        {
            "578080": {
                "appid": 578080,
                "name": "PUBG",
                "positive": 10,
                "negative": 5,
                "owners": "100,000,000 .. 200,000,000",
                "ccu": 800000,
            },
            "739630": {
                "appid": 739630,
                "name": "Phasmophobia",
                "positive": "7",
                "negative": None,
                "ccu": 15000,
            },
            "junk": "ignored",
        }
    )
    assert [(r.appid, r.positive, r.negative) for r in rows] == [(578080, 10, 5), (739630, 7, 0)]


def test_steamspy_rejects_non_dict():
    with pytest.raises(ValueError):
        steamspy.parse_tag_response(["not", "a", "dict"])


def test_players_ok():
    c = steam_api.parse_players(381210, {"response": {"player_count": 41969, "result": 1}})
    assert (c.players, c.error) == (41969, None)


def test_players_no_data_is_not_an_error_count():
    # What Steam answers (with HTTP 404) for an app that has no player stats.
    c = steam_api.parse_players(1, {"response": {"result": 42}})
    assert c.players is None
    assert c.error == "result=42"


def test_players_malformed():
    assert steam_api.parse_players(1, "<html>").error == "malformed response"


def test_steamspy_empty_answer_means_unavailable():
    class Throttled:
        def get_json(self, url, params=None, accept=(200,)):
            return {}

    with pytest.raises(ValueError, match="no games"):
        steamspy.fetch_tag(Throttled(), wait=0)


def test_steamspy_union_survives_one_empty_tag(monkeypatch):
    monkeypatch.setattr(steamspy.time, "sleep", lambda s: None)

    class OneTagThrottled:
        def get_json(self, url, params=None, accept=(200,)):
            if params["tag"] == "Horror":
                return {}
            return {"1": {"name": "A"}, "2": {"name": "B"}}

    rows = steamspy.fetch_tags(
        OneTagThrottled(), ["Horror", "Survival Horror", "Lovecraftian"], log=lambda m: None
    )
    assert sorted(r.appid for r in rows) == [1, 2]


def test_steamspy_union_fails_when_every_tag_is_empty(monkeypatch):
    monkeypatch.setattr(steamspy.time, "sleep", lambda s: None)

    class Down:
        def get_json(self, url, params=None, accept=(200,)):
            return {}

    with pytest.raises(ValueError, match="any horror tag"):
        steamspy.fetch_tags(Down(), ["Horror", "Lovecraftian"], log=lambda m: None)
