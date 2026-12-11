"""The weekly report's briefing and the checks that drop a bad summary."""

from horror_radar.agent.weekly import brief, check_summary

DATA = {
    "rising": {
        "games": [
            {
                "name": "Scorn",
                "ratio": 3.3,
                "recent": 186,
                "baseline": 49,
                "young": False,
                "discount_pct": 90,
            },
            {
                "name": "Subnautica 2",
                "ratio": 2.05,
                "recent": 16829,
                "baseline": 8209,
                "young": False,
            },
        ]
    },
    "new_releases": [{"name": "Don't Fret", "players_now": 23}],
    "most_played": [{"name": "Dead by Daylight", "players_now": 28972}],
}


def test_brief_words_ratios_and_discounts_per_language():
    es, en = brief(DATA, "es"), brief(DATA, "en")
    assert "unas 3,3 veces su nivel normal" in es and "rebajado un 90 %" in es
    assert "de 8.209 a 16.829 jugadores" in es and "Dead by Daylight: 28.972" in es
    assert "about 3.3 times its normal" in en and "on sale at 90% off" in en
    assert "Subnautica 2: about 2 times its normal" in en


def test_a_good_summary_passes():
    text = (
        "Scorn is at about 3.3 times its normal (from 49 to 186 players), on sale at 90% off. "
        "Among new releases, Don't Fret has 23 players. Dead by Daylight leads with 28,972."
    )
    assert check_summary(text, DATA, brief(DATA, "en")) == []


def test_invented_figures_and_a_missing_leader_drop_it():
    text = "Scorn tripled to 500 players. Subnautica 2 remains the most played."
    problems = check_summary(text, DATA, brief(DATA, "en"))
    assert "unsupported figure 500" in problems
    assert "leaves out Dead by Daylight" in problems
