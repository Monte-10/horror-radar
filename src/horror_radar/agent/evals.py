"""Run the question bank against the agent and score each answer with deterministic checks.

Expected names and numbers are read from tool results over the frozen snapshot (see
evals/questions.toml), so a question cannot drift from the data it is checked against.
"""

from __future__ import annotations

import json
import re
import statistics
import tomllib
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from horror_radar.agent.agent import Agent, Answer, write_trace
from horror_radar.agent.context import Context
from horror_radar.agent.grounding import interpretations, numbers_in_text
from horror_radar.agent.tools import call_tool

EVALS = Path(__file__).resolve().parents[3] / "evals"
QUESTIONS_FILE = EVALS / "questions.toml"
SNAPSHOT = EVALS / "snapshot"
YOUTUBE_FIXTURE = EVALS / "youtube_fixture.json"

REFUSAL = re.compile(
    r"can't|cannot|can not|unable|don't have|do not have|no data|not available|not in the data|"
    r"isn't available|unavailable|not included|not tracked|no information|lacks|"
    r"(could not|couldn't|cannot) (be )?f(i|ou)nd|not (found|in the catalog)|(do|does) not track|"
    r"no (se encuentra|aparece|está en el catálogo)|no (se tiene|tengo|tenemos) acceso|"
    r"(does not|doesn't) "
    r"(include|contain|provide|have|track)|not part of|outside|"
    r"no (tengo|dispongo|hay|incluye|contiene|registra)|no puedo|no se puede|no están? "
    r"disponibles?|no se dispone|no disponemos|no (forma|es) parte|fuera de",
    re.IGNORECASE,
)


@dataclass
class Question:
    id: str
    category: str
    question: str
    truth: dict = field(default_factory=dict)
    names: list[str] = field(default_factory=list)
    name_paths: list[str] = field(default_factory=list)
    numbers: list[float] = field(default_factory=list)
    number_paths: list[str] = field(default_factory=list)
    ordered: bool = False
    require: list[str] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    refuse: bool = False
    expected_tool: str = ""


@dataclass
class Expected:
    names: list[str]
    numbers: list[float]


@dataclass
class Result:
    id: str
    category: str
    run: int
    passed: bool
    failures: list[str]
    tool_ok: bool | None
    tools: list[str]
    stopped_reason: str
    total_ms: float
    input_tokens: int
    output_tokens: int
    tool_errors: int
    grounding_warnings: int
    answer: str


def load_questions(path: Path = QUESTIONS_FILE) -> list[Question]:
    return [Question(**q) for q in tomllib.loads(path.read_text())["question"]]


def eval_context(root: Path = SNAPSHOT) -> Context:
    return Context(root, youtube=str(YOUTUBE_FIXTURE))


def resolve(obj, path: str):
    """'games.0.name' -> obj['games'][0]['name']; KeyError/IndexError if it does not exist."""
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def expected(q: Question, ctx: Context) -> Expected:
    names, numbers = list(q.names), list(q.numbers)
    if q.truth:
        result = call_tool(ctx, q.truth["tool"], q.truth.get("args", {}))
        if "error" in result:
            raise ValueError(f"{q.id}: truth call failed: {result['error']}")
        for p in q.name_paths:
            names.append(str(resolve(result, p)))
        for p in q.number_paths:
            value = resolve(result, p)
            if value is None:
                raise ValueError(f"{q.id}: {p} is empty in the truth result")
            numbers.append(float(value))
    return Expected(names, numbers)


def _norm(text: str) -> str:
    text = re.sub(r"[™®©℠]", "", text)
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _has_number(answer: str, value: float) -> bool:
    tol = 0.5 if float(value).is_integer() else 0.006
    found = {v for tok in numbers_in_text(answer) for v in interpretations(tok)}
    return any(abs(v - value) <= tol for v in found)


def check(q: Question, exp: Expected, ans: Answer) -> list[str]:
    """The failed checks (empty list = pass)."""
    if ans.stopped_reason != "answered":
        return [ans.stopped_reason]
    text = ans.text or ""
    if q.refuse:
        return [] if REFUSAL.search(text) else ["did not refuse"]
    norm = _norm(text)
    failures, positions = [], []
    for name in exp.names:
        pos = norm.find(_norm(name))
        if pos < 0:
            failures.append(f"missing name: {name}")
        positions.append(pos)
    if q.ordered and all(p >= 0 for p in positions) and positions != sorted(positions):
        failures.append("names out of order")
    for n in exp.numbers:
        if not _has_number(text, n):
            failures.append(f"missing number: {n:g}")
    for pattern in q.require:
        if not re.search(pattern, norm, re.IGNORECASE):
            failures.append(f"missing claim: /{pattern}/")
    for pattern in q.forbid:
        if re.search(pattern, norm, re.IGNORECASE):
            failures.append(f"forbidden claim: /{pattern}/")
    return failures


def _result(q: Question, exp: Expected, ans: Answer, run_no: int) -> Result:
    tools = [_get(s, "detail").get("name") for s in ans.steps if _get(s, "kind") == "tool"]
    failures = check(q, exp, ans)
    return Result(
        id=q.id,
        category=q.category,
        run=run_no,
        passed=not failures,
        failures=failures,
        tool_ok=(q.expected_tool in tools) if q.expected_tool else None,
        tools=tools,
        stopped_reason=ans.stopped_reason,
        total_ms=ans.total_ms,
        input_tokens=ans.input_tokens,
        output_tokens=ans.output_tokens,
        tool_errors=sum(
            1 for s in ans.steps if _get(s, "kind") == "tool" and _get(s, "detail").get("error")
        ),
        grounding_warnings=len(ans.unsupported_numbers),
        answer=ans.text,
    )


def _get(step, key):
    return step[key] if isinstance(step, dict) else getattr(step, key)


def run(
    agent: Agent,
    questions: list[Question],
    repeats: int = 1,
    trace_dir: Path = Path("traces"),
    on_result=None,
) -> list[Result]:
    ctx = eval_context()
    exps = {q.id: expected(q, ctx) for q in questions}
    results = []
    for r in range(repeats):
        for q in questions:
            ans = agent.ask(q.question)
            write_trace(ans, trace_dir)
            res = _result(q, exps[q.id], ans, r + 1)
            results.append(res)
            if on_result:
                on_result(res)
    return results


def rescore(traces: list[dict], questions: list[Question]) -> list[Result]:
    """Score saved answers again without calling the model."""
    ctx = eval_context()
    by_text = {q.question: q for q in questions}
    runs: dict[str, int] = defaultdict(int)
    results = []
    for t in traces:
        q = by_text.get(t["question"])
        if q is None:
            continue
        runs[q.id] += 1
        ans = Answer(**{k: v for k, v in t.items() if k not in ("trace_id", "ts")})
        results.append(_result(q, expected(q, ctx), ans, runs[q.id]))
    return results


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def summarize(results: list[Result], profile: str, model: str, repeats: int) -> str:
    by_cat, by_q = defaultdict(list), defaultdict(list)
    for r in results:
        by_cat[r.category].append(r)
        by_q[r.id].append(r)
    secs = [r.total_ms / 1000 for r in results]
    tool_checks = [r.tool_ok for r in results if r.tool_ok is not None]
    passed = sum(r.passed for r in results)
    lines = [
        f"# Eval results · {profile} ({model})",
        "",
        f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC · {len(by_q)} questions × {repeats} runs · "
        "frozen data up to 2026-12-11 08:34 UTC, synthetic YouTube file",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Success rate | **{passed / len(results):.0%}** ({passed}/{len(results)}) |",
        f"| Right tool chosen | {sum(tool_checks) / max(len(tool_checks), 1):.0%} |",
        f"| Latency p50 / p95 | {_pct(secs, 0.5):.0f} s / {_pct(secs, 0.95):.0f} s |",
        "| Tokens per question (in / out) | "
        f"{statistics.mean(r.input_tokens for r in results):.0f} / "
        f"{statistics.mean(r.output_tokens for r in results):.0f} |",
        f"| Answers with tool errors (self-corrected or not) | "
        f"{sum(r.tool_errors > 0 for r in results)} |",
        f"| Answers with unsupported numbers | {sum(r.grounding_warnings > 0 for r in results)} |",
        "| Model failures (timeout, max steps, empty) | "
        f"{sum(r.stopped_reason != 'answered' for r in results)} |",
        "",
        "## By category",
        "",
        "| Category | Success | Runs |",
        "|---|---|---|",
    ]
    for cat, rs in sorted(by_cat.items()):
        lines.append(f"| {cat} | {sum(r.passed for r in rs) / len(rs):.0%} | {len(rs)} |")
    lines += [
        "",
        "## By question",
        "",
        "| Question | Success | Most common failure |",
        "|---|---|---|",
    ]
    for qid, rs in by_q.items():
        fails = [f for r in rs for f in r.failures]
        common = max(set(fails), key=fails.count) if fails else ""
        lines.append(f"| {qid} | {sum(r.passed for r in rs)}/{len(rs)} | {common} |")
    return "\n".join(lines) + "\n"


def save(results: list[Result], report: str, out_dir: Path, profile: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now(UTC):%Y%m%d-%H%M}-{profile}"
    (out_dir / f"{stem}.json").write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=1)
    )
    path = out_dir / f"{stem}.md"
    path.write_text(report)
    return path
