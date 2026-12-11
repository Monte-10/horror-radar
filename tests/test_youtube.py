from datetime import UTC, datetime

import pytest

from horror_radar.http import FetchError
from horror_radar.sources import youtube

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class FakeClient:
    """Answers search and videos calls from canned JSON and records what was asked."""

    def __init__(self, search, videos=None):
        self.answers = {"search": search, "videos": videos}
        self.calls = []

    def get_json(self, url, params=None, accept=(200,), headers=None):
        self.calls.append((url, params, headers))
        return self.answers[url.rsplit("/", 1)[1]]


def item(vid, title, channel="Some Channel"):
    return {
        "id": {"videoId": vid},
        "snippet": {
            "title": title,
            "channelTitle": channel,
            "channelId": f"UC{vid}",
            "publishedAt": "2026-12-09T18:00:00Z",
        },
    }


@pytest.mark.parametrize(
    ("title", "game", "expected"),
    [
        ("SCORN - Full Playthrough", "Scorn", True),
        ("I was scorned by this game", "Scorn", False),
        ("Cronos: The New Dawn | Part 1", "Cronos: The New Dawn", True),
        ("A Game About Digging A Hole - all endings", "A Game About Digging A Hole™", True),
        ("Pokémon horror mod", "Pokemon", True),
        ("anything", "™", False),
        ("【ホラー】履歴死ョ 実況 #1", "履歴死ョ", True),
        ("Капсульный отель", "Capsule Hotel", False),
    ],
)
def test_mentions_matches_whole_names(title, game, expected):
    assert youtube.mentions(title, game) is expected


def test_keeps_titled_videos_most_viewed_first_with_key_in_header_only():
    client = FakeClient(
        search={
            "items": [
                item("a", "Scorn &amp; me: part 1"),
                item("b", "scorned again"),  # title does not name the game
                item("c", "SCORN ending explained"),
            ]
        },
        videos={
            "items": [
                {"id": "a", "statistics": {"viewCount": "1200"}},
                {"id": "c", "statistics": {"viewCount": "54000"}},
            ]
        },
    )
    videos = youtube.recent_videos(client, "SECRET", "Scorn", NOW)
    assert [(v.id, v.views) for v in videos] == [("c", 54000), ("a", 1200)]
    assert videos[1].title == "Scorn & me: part 1"  # HTML entities decoded
    search_params = client.calls[0][1]
    assert search_params["publishedAfter"] == "2026-12-04T12:00:00Z"
    assert search_params["videoCategoryId"] == "20"
    assert client.calls[1][1]["id"] == "a,c"
    for _url, params, headers in client.calls:
        assert headers == {"X-Goog-Api-Key": "SECRET"}
        assert "SECRET" not in str(params)


def test_no_matching_titles_skips_the_videos_call():
    client = FakeClient(search={"items": [item("b", "scorned again")]})
    assert youtube.recent_videos(client, "k", "Scorn", NOW) == []
    assert len(client.calls) == 1


def test_quota_and_other_errors():
    quota = {"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}
    with pytest.raises(youtube.QuotaExceeded):
        youtube.recent_videos(FakeClient(search=quota), "k", "Scorn", NOW)
    bad_key = {"error": {"code": 400, "message": "bad", "errors": [{"reason": "keyInvalid"}]}}
    with pytest.raises(FetchError, match="keyInvalid"):
        youtube.recent_videos(FakeClient(search=bad_key), "k", "Scorn", NOW)


@pytest.mark.parametrize(
    ("game", "expected"),
    [
        ("Secret Neighbor: Hello Neighbor Multiplayer", "Secret Neighbor"),
        ("Lobotomy Corporation | Monster Management Simulation", "Lobotomy Corporation"),
        ("Capsule Hotel | カプセルホテル", "Capsule Hotel"),
        ("Cronos: The New Dawn", "Cronos: The New Dawn"),  # one word alone is too vague
        ("Into the Dead: Our Darkest Days", "Into the Dead"),
        ("Half-Life: Alyx", "Half-Life: Alyx"),  # "Half-Life" alone is another game
        ("Buckshot Roulette", "Buckshot Roulette"),
    ],
)
def test_search_name_drops_subtitles(game, expected):
    assert youtube.search_name(game) == expected


def test_query_override_still_requires_the_name_in_the_title():
    client = FakeClient(
        search={"items": [item("a", "INSIDE - full playthrough"), item("b", "Playdead's Limbo")]},
        videos={"items": [{"id": "a", "statistics": {"viewCount": "10"}}]},
    )
    videos = youtube.recent_videos(client, "k", "INSIDE", NOW, query="INSIDE Playdead")
    assert [v.id for v in videos] == ["a"]
    assert client.calls[0][1]["q"] == "INSIDE Playdead"


def test_longer_names_finds_games_that_contain_this_one():
    catalog = ["Subnautica", "Subnautica 2", "The Forest", "Sons Of The Forest", "Scorn"]
    assert youtube.longer_names("Subnautica", catalog) == ["Subnautica 2"]
    assert youtube.longer_names("The Forest", catalog) == ["Sons Of The Forest"]
    assert youtube.longer_names("Subnautica 2", catalog) == []


def test_titles_naming_a_longer_game_are_left_out():
    client = FakeClient(
        search={
            "items": [
                item("a", "Subnautica 2 early access first look"),
                item("b", "Subnautica - 100% walkthrough"),
            ]
        },
        videos={"items": [{"id": "b", "statistics": {"viewCount": "10"}}]},
    )
    videos = youtube.recent_videos(client, "k", "Subnautica", NOW, exclude=["Subnautica 2"])
    assert [v.id for v in videos] == ["b"]
