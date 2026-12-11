"""The weekly report: facts computed by the tools, plus a short summary written by the model.

The facts are deterministic (the same tools the agent uses). The model only writes a summary of
them, in Spanish and English; the grounding check runs on it, and a summary with figures that
are not in the facts is dropped (the report still ships, without it). The report holds Steam data
only: YouTube's API policies forbid keeping its data, so videos stay on each game's page.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from horror_radar.agent.agent import strip_thinking
from horror_radar.agent.context import Context
from horror_radar.agent.grounding import unsupported_numbers
from horror_radar.agent.llm import LLM, LLMError
from horror_radar.agent.tools import call_tool

LIST_SIZE = 10
LANGS = {"es": "Spanish (Spain)", "en": "English"}

SUMMARY_PROMPT = """You write the weekly summary of Horror Radar, which tracks Steam horror \
games. Below are this week's FACTS as JSON. Write 3 to 5 short sentences in {language} for a \
horror-games YouTube channel: which games are taking off and by how much, which new releases \
are being played, and anything notable (a sale behind a jump, a small game with a big ratio).

Rules: use ONLY figures that appear in the FACTS (rounding is fine) and compute nothing new. The \
ratio is a multiple of the game's own normal: x2 = about twice its usual players, never a \
percentage. Say when a jump may come from a discount. Plain text, no lists, no emojis, no title.

FACTS:
{facts}"""


def week_label(ctx: Context) -> str:
    year, week, _ = ctx.latest.isocalendar()
    return f"{year}-W{week:02d}"


def facts(ctx: Context) -> dict:
    rising = call_tool(ctx, "top_rising", {"window": 7, "limit": LIST_SIZE})
    new = call_tool(ctx, "most_played", {"only_new": True, "limit": LIST_SIZE})
    played = call_tool(ctx, "most_played", {"limit": LIST_SIZE})
    for result in (rising, new, played):
        if "error" in result:
            raise RuntimeError(result["error"])
    keep = ("rank", "name", "appid", "ratio", "recent", "baseline", "young", "discount_pct")
    return {
        "week": week_label(ctx),
        "from": f"{ctx.latest - timedelta(days=7):%Y-%m-%d}",
        "to": f"{ctx.latest:%Y-%m-%d}",
        "data_until": f"{ctx.latest:%Y-%m-%dT%H:%M}Z",
        "games_tracked": len(ctx.games),
        "rising": {
            "passing": rising["passing"],
            "filter": rising["filter"],
            "games": [{k: g[k] for k in keep if k in g} for g in rising["games"]],
        },
        "new_releases": [
            {k: g[k] for k in ("rank", "name", "appid", "release_date", "players_now")}
            for g in new["games"]
        ],
        "most_played": [
            {k: g[k] for k in ("rank", "name", "appid", "players_now")} for g in played["games"]
        ],
    }


def summarize(llm: LLM, data: dict, lang: str) -> dict:
    """{'text': ..., 'unsupported': [...]} or {'error': ...}; text is empty if not grounded."""
    prompt = SUMMARY_PROMPT.format(language=LANGS[lang], facts=json.dumps(data, ensure_ascii=False))
    try:
        reply = llm.chat([{"role": "user", "content": prompt}])
    except LLMError as e:
        return {"text": "", "error": str(e)}
    text = strip_thinking(reply.content)
    missing = unsupported_numbers(text, [data])
    return {"text": "" if missing or not text else text, "unsupported": missing}


def build(ctx: Context, llm: LLM | None) -> dict:
    report = {"facts": facts(ctx), "summary": {}, "model": None, "notes": []}
    if llm is not None:
        report["model"] = llm.profile.model
        for lang in LANGS:
            s = summarize(llm, report["facts"], lang)
            if s["text"]:
                report["summary"][lang] = s["text"]
            else:
                why = s.get("error") or f"unsupported figures {s.get('unsupported')}"
                report["notes"].append(f"{lang} summary dropped: {why}")
    return report


def write(report: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report['facts']['week']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    return path
