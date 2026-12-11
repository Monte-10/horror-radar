"""The agent's tools and eval bank, against the frozen snapshot in evals/snapshot."""

import pytest

from horror_radar.agent.agent import Answer
from horror_radar.agent.evals import check, eval_context, expected, load_questions
from horror_radar.agent.grounding import unsupported_numbers
from horror_radar.agent.tools import TOOLS, call_tool


@pytest.fixture(scope="module")
def ctx():
    return eval_context()


QUESTIONS = load_questions()


def test_bank_size_and_unique_ids():
    ids = [q.id for q in QUESTIONS]
    assert 30 <= len(ids) <= 50
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("q", QUESTIONS, ids=lambda q: q.id)
def test_every_expected_value_resolves(ctx, q):
    exp = expected(q, ctx)
    assert q.refuse or exp.names or exp.numbers or q.require


def test_schemas_are_valid_openai_functions():
    for t in TOOLS:
        s = t.schema()
        assert s["type"] == "function" and s["function"]["parameters"]["type"] == "object"


def test_unknown_tool_and_bad_args_go_back_as_errors(ctx):
    assert "error" in call_tool(ctx, "nope", {})
    assert "error" in call_tool(ctx, "compare", {"games": ["Phasmophobia"]})
    assert "error" in call_tool(ctx, "game_details", {"game": "zzzz not a game"})


def test_ambiguous_name_lists_candidates(ctx):
    err = call_tool(ctx, "game_details", {"game": "phasmo"})["error"]
    assert "Phasmophobia" in err and "Phasmonauts" in err


def test_coverage_never_sums_views(ctx):
    r = call_tool(ctx, "coverage", {"game": "Buckshot Roulette"})
    assert [v["views"] for v in r["videos"]] == [40000, 25000]
    assert "total" not in str(r).lower().replace("do not add", "")


def test_coverage_for_a_game_not_searched(ctx):
    assert call_tool(ctx, "coverage", {"game": "Phasmophobia"})["searched"] is False


def test_check_passes_a_good_answer_and_fails_a_mislabelled_one(ctx):
    q = next(q for q in QUESTIONS if q.id == "rising-label-en")
    exp = expected(q, ctx)
    good = Answer(q.question, "Buckshot Roulette is at x2.06, about twice its normal.", "p", "m")
    bad = Answer(q.question, "Buckshot Roulette is up 106% (ratio 2.06).", "p", "m")
    assert check(q, exp, good) == []
    assert check(q, exp, bad) == ["forbidden claim: /\\b10[56]\\s?%/"]


def test_grounding_ignores_dates_and_flags_invented_figures():
    evidence = [{"ratio": 2.06, "recent": 2983}]
    assert (
        unsupported_numbers("On 2026-12-11 it was at x2.06 (2,983 players), 2.06x", evidence) == []
    )
    assert unsupported_numbers("It has 5,000 players", evidence) == ["5,000"]


def test_judge_cases_resolve_and_are_balanced(ctx):
    from horror_radar.agent.judge import load_cases, parse_verdict, reference

    cases = load_cases()
    assert {c.expected for c in cases} == {"good", "bad"}
    for c in cases:
        assert "error" not in reference(ctx, c.truth), c.id
    v = parse_verdict(
        '<think>x</think>{"answers_question": true, "labels_correct": false, '
        '"consistent": true, "reason": "r"}'
    )
    assert v.good is False and not v.error


def test_language_rule_follows_the_question():
    from horror_radar.agent.agent import language_rule

    for q in QUESTIONS:
        want = "Spanish" if q.id.endswith("-es") else "English"
        assert want in language_rule(q.question), q.id
