"""LLM judge: grades wording, labels and conclusions the exact checks cannot see.
Adapted from football-analyst; the reference is the tool result the question's truth names."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from horror_radar.agent.context import Context
from horror_radar.agent.llm import LLM, LLMError
from horror_radar.agent.tools import call_tool

CASES_FILE = Path(__file__).resolve().parents[3] / "evals" / "judge_cases.toml"
CRITERIA = ("answers_question", "labels_correct", "consistent")

JUDGE_PROMPT = """You grade answers from an agent about Steam horror games' player data.
You get the QUESTION, the REFERENCE (the correct tool result, with notes on what each field
means) and the ANSWER. Grade only these three things:

1. answers_question: it gives what was asked (the right game, list or figure), not something
   else and not "no data". Asking which of several games with similar names is meant counts.
2. labels_correct: every figure is called by its real name. The take-off ratio is a multiple of
   the game's own normal (x2 = about twice), not a percentage growth; a daily peak is not an
   average or a total; players_now is one snapshot; YouTube views belong to single videos and
   must not be summed or turned into a channel score.
3. consistent: no claim contradicts the reference or the answer's own figures, no invented
   facts, and a game on sale (discount_pct) is not presented as growing for sure on its merits.

Figures may be rounded. Extra context you cannot check is fine unless it contradicts something.
Reply with JSON only:
{"answers_question": true, "labels_correct": true, "consistent": true,
 "reason": "<one short sentence>"}"""


@dataclass
class Verdict:
    answers_question: bool | None
    labels_correct: bool | None
    consistent: bool | None
    reason: str
    error: str = ""

    @property
    def good(self) -> bool | None:
        values = [getattr(self, c) for c in CRITERIA]
        return None if None in values else all(values)


@dataclass
class Case:
    id: str
    question: str
    truth: dict
    answer: str
    expected: str  # "good" | "bad"
    why: str


def reference(ctx: Context, truth: dict) -> str:
    result = call_tool(ctx, truth["tool"], truth.get("args", {}))
    return json.dumps(result, ensure_ascii=False, default=str)


def parse_verdict(text: str) -> Verdict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    values = {c: data.get(c) if isinstance(data.get(c), bool) else None for c in CRITERIA}
    error = "" if None not in values.values() else f"unreadable verdict: {text[:200]}"
    return Verdict(**values, reason=str(data.get("reason", "")), error=error)


def judge(llm: LLM, question: str, ref: str, answer: str) -> Verdict:
    messages = [
        {"role": "system", "content": JUDGE_PROMPT},
        {
            "role": "user",
            "content": f"QUESTION: {question}\n\nREFERENCE: {ref}\n\nANSWER:\n{answer}",
        },
    ]
    try:
        reply = llm.chat(messages)
    except LLMError as e:
        return Verdict(None, None, None, "", error=str(e))
    return parse_verdict(reply.content)


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    return [Case(**c) for c in tomllib.loads(path.read_text())["case"]]


def calibrate(llm: LLM, ctx: Context, cases: list[Case], on_case=None) -> list[dict]:
    out = []
    for case in cases:
        v = judge(llm, case.question, reference(ctx, case.truth), case.answer)
        row = {"id": case.id, "expected": case.expected, "why": case.why, **asdict(v)}
        row["judged"] = None if v.good is None else ("good" if v.good else "bad")
        out.append(row)
        if on_case:
            on_case(row)
    return out


def calibration_report(rows: list[dict], profile: str, model: str) -> str:
    judged = [r for r in rows if r["judged"]]
    agree = sum(r["judged"] == r["expected"] for r in judged)
    bad = [r for r in judged if r["expected"] == "bad"]
    good = [r for r in judged if r["expected"] == "good"]
    lines = [
        f"# Judge calibration · {profile} ({model})",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Agreement with the hand labels | **{_pct(agree, len(judged))}** "
        f"({agree}/{len(judged)}) |",
        f"| Bad answers caught | {sum(r['judged'] == 'bad' for r in bad)}/{len(bad)} |",
        f"| Good answers flagged as bad | {sum(r['judged'] == 'bad' for r in good)}/{len(good)} |",
        f"| Unreadable verdicts or model failures | {len(rows) - len(judged)} |",
        "",
        "| Case | Expected | Judge | Judge's reason |",
        "|---|---|---|---|",
    ]
    for r in rows:
        mark = "" if r["judged"] == r["expected"] else " ✗"
        reason = (r["reason"] or r["error"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {r['id']} | {r['expected']} | {r['judged']}{mark} | {reason} |")
    return "\n".join(lines) + "\n"


def judge_results(llm: LLM, ctx: Context, results: list[dict], questions: dict, on_row=None):
    """Judges saved eval answers. Refusals are left to the exact checks."""
    out, refs = [], {}
    for r in results:
        q = questions.get(r["id"])
        if not q or not q.truth or r["stopped_reason"] != "answered":
            continue
        if q.id not in refs:
            refs[q.id] = reference(ctx, q.truth)
        v = judge(llm, q.question, refs[q.id], r["answer"])
        row = {"id": r["id"], "run": r["run"], "exact_pass": r["passed"], **asdict(v)}
        row["good"] = v.good
        out.append(row)
        if on_row:
            on_row(row)
    return out


def results_report(rows: list[dict], source: str, profile: str, model: str) -> str:
    judged = [r for r in rows if r["good"] is not None]
    good = sum(r["good"] for r in judged)
    both = sum(r["good"] and r["exact_pass"] for r in judged)
    lines = [
        f"# Judged answers · judge {profile} ({model})",
        "",
        f"Answers from `{source}`. Refusals are left to the exact checks.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Exact checks pass | {_pct(sum(r['exact_pass'] for r in judged), len(judged))} |",
        f"| Judge: complete and well labelled | {_pct(good, len(judged))} |",
        f"| Both | **{_pct(both, len(judged))}** ({both}/{len(judged)}) |",
        f"| Unreadable verdicts or model failures | {len(rows) - len(judged)} |",
    ]
    for c in CRITERIA:
        lines.append(f"| {c} | {_pct(sum(bool(r[c]) for r in judged), len(judged))} |")
    lines += ["", "## Exact checks pass, judge says bad", "", "| Question | Run | Reason |"]
    lines.append("|---|---|---|")
    for r in judged:
        if r["exact_pass"] and not r["good"]:
            lines.append(f"| {r['id']} | {r['run']} | {r['reason'].replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "n/a"
