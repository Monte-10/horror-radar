"""The agent loop: the model calls tools until it can answer, then a grounding check makes sure
every figure in the answer came from a tool result. Adapted from football-analyst."""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from horror_radar.agent.context import Context
from horror_radar.agent.grounding import unsupported_numbers
from horror_radar.agent.llm import LLM, LLMError
from horror_radar.agent.tools import TOOLS, call_tool

MAX_STEPS = 8

SYSTEM_PROMPT = """You are the analyst of Horror Radar, which tracks {games} Steam horror games: \
concurrent players about every 6 hours, store reviews daily, and a take-off signal that compares \
each game with its own normal. Data up to {latest} UTC. Answer briefly using ONLY figures \
returned by the tools. {language}

How to work:
- Pick the tool that fits: top_rising (games taking off), most_played (players right now),
  game_details (one game), compare (several games), coverage (YouTube videos of one game),
  find_game (when unsure of a name).
- Keep each tool's default arguments unless the question asks for something else (a different
  window, minimum or number of games).
- If a tool returns an error, fix the call (for example, use one of the names it suggests).
- Open with the direct answer and its number, then add context. No headings.
- Name each figure for what it is (the notes in each result say what it means): a ratio of x2 is
  "about twice its normal", not "+200%"; a daily peak is not an average; review counts are the
  store's English-language view.
- If a game has discount_pct, say the jump may come from the discount.
- Only if a result has young = true, say the comparison is shaky (little history).
- YouTube: quote videos one by one with their views. Never add views up, count videos as a score,
  or rank channels.
- Quote figures as returned (rounding is fine). Do not compute new figures.
- The data has no sales, revenue, wishlists, owners or Twitch. If the tools cannot answer, say so.
- No emojis.
"""

SPANISH = re.compile(
    r"[¿¡ñáéíóú]|\b(qu[eé]|cu[aá]l(es)?|cu[aá]ntos?|est[aá]|hay|tiene|juegos?|ahora|entre)\b",
    re.IGNORECASE,
)


def language_rule(question: str) -> str:
    """Small models drift into English; telling them the language explicitly fixes it."""
    return "Answer in Spanish." if SPANISH.search(question) else "Answer in English."


@dataclass
class Step:
    kind: str  # "llm" | "tool" | "grounding"
    latency_ms: float
    detail: dict = field(default_factory=dict)


@dataclass
class Answer:
    question: str
    text: str
    profile: str
    model: str
    steps: list[Step] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unsupported_numbers: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    total_ms: float = 0.0
    stopped_reason: str = "answered"  # answered | max_steps | llm_error | empty


class Agent:
    def __init__(self, llm: LLM, ctx_factory: Callable[[], Context]):
        self.llm = llm
        self.ctx_factory = ctx_factory
        self.tool_schemas = [t.schema() for t in TOOLS]

    def ask(self, question: str, on_step: Callable[[Step], None] | None = None) -> Answer:
        p = self.llm.profile
        answer = Answer(question=question, text="", profile=p.name, model=p.model)
        start = time.perf_counter()

        def add(step: Step) -> None:
            answer.steps.append(step)
            if on_step:
                on_step(step)

        ctx = self.ctx_factory()
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(
                    games=len(ctx.games),
                    latest=f"{ctx.latest:%Y-%m-%d %H:%M}",
                    language=language_rule(question),
                ),
            },
            {"role": "user", "content": question},
        ]
        evidence: list = [question]
        grounding_retry = empty_retry = False

        for _ in range(MAX_STEPS):
            t0 = time.perf_counter()
            try:
                reply = self.llm.chat(messages, self.tool_schemas)
            except LLMError as e:
                add(Step("llm", (time.perf_counter() - t0) * 1000, {"error": str(e)}))
                answer.stopped_reason = "llm_error"
                answer.text = f"I could not finish the answer: {e}"
                break
            answer.input_tokens += reply.input_tokens
            answer.output_tokens += reply.output_tokens
            add(
                Step(
                    "llm",
                    reply.latency_ms,
                    {"tool_calls": [c.name for c in reply.tool_calls]},
                )
            )
            if p.context_window and reply.input_tokens >= 0.9 * p.context_window:
                answer.warnings.append(
                    f"Context almost full ({reply.input_tokens} of {p.context_window} tokens)."
                )
            messages.append(reply.raw_message)

            if reply.tool_calls:
                for call in reply.tool_calls:
                    t0 = time.perf_counter()
                    result = call_tool(ctx, call.name, call.arguments)
                    add(
                        Step(
                            "tool",
                            (time.perf_counter() - t0) * 1000,
                            {
                                "name": call.name,
                                "args": call.arguments,
                                "error": result.get("error"),
                            },
                        )
                    )
                    evidence += [call.arguments, result]
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": json.dumps(result, ensure_ascii=False, default=str),
                        }
                    )
                continue

            text = strip_thinking(reply.content)
            if not text:
                if not empty_retry:
                    empty_retry = True
                    messages.append(
                        {"role": "user", "content": "Your reply was empty. Call a tool or answer."}
                    )
                    continue
                answer.stopped_reason = "empty"
                answer.text = "I did not reach an answer: the model replied with nothing."
                break
            missing = unsupported_numbers(text, evidence)
            add(Step("grounding", 0, {"unsupported": missing}))
            if missing and not grounding_retry:
                grounding_retry = True
                messages.append(
                    {
                        "role": "user",
                        "content": "Automatic check: these numbers in your answer are not in the "
                        f"tool results: {', '.join(missing)}. Rewrite the answer using only "
                        "figures from the results (or call a tool for what is missing).",
                    }
                )
                continue
            answer.text = text
            if missing:
                answer.unsupported_numbers = missing
                answer.warnings.append(f"Numbers not backed by the data: {', '.join(missing)}.")
            break
        else:
            answer.stopped_reason = "max_steps"
            answer.text = "I did not reach an answer within the maximum number of steps."

        answer.total_ms = (time.perf_counter() - start) * 1000
        return answer


def strip_thinking(text: str) -> str:
    """qwen3 may return its reasoning inside <think> tags."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def write_trace(answer: Answer, trace_dir: Path = Path("traces")) -> Path:
    trace_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    path = trace_dir / f"{now:%Y-%m-%d}.jsonl"
    record = {"trace_id": uuid.uuid4().hex, "ts": now.isoformat(), **asdict(answer)}
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path
