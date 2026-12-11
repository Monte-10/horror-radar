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
LANGS = ("es", "en")
# The model sees only the head of each list, already worded: an 8B model on a CPU runner turned
# raw ratios into wrong phrases ("x3.3, almost double") and mixed the lists up.
BRIEF_SIZE = {"rising": 5, "new_releases": 3, "most_played": 3}

PROMPTS = {
    "es": """Escribe el resumen semanal de Horror Radar, que sigue los juegos de terror de \
Steam, para un canal de YouTube de juegos de terror. Usa el BRIEFING de abajo.

Escribe EXACTAMENTE 3 frases en español de España, en un solo párrafo:
1. Los juegos que despegan esta semana (los 2 o 3 primeros), con sus cifras.
2. Los estrenos más jugados.
3. Los más jugados en general.

Reglas: copia las cifras y expresiones del BRIEFING tal cual (por ejemplo "unas 3,7 veces su \
nivel normal"); no calcules nada ni inventes cifras, causas ni comparaciones. Si el BRIEFING \
dice que un juego está rebajado, dilo. Sin títulos, listas ni emojis.

BRIEFING:
{brief}""",
    "en": """Write the weekly summary of Horror Radar, which tracks Steam horror games, for a \
horror-games YouTube channel. Use the BRIEFING below.

Write EXACTLY 3 sentences in English, as one paragraph:
1. The games taking off this week (the first 2 or 3), with their figures.
2. The most played new releases.
3. The most played games overall.

Rules: copy the figures and phrases from the BRIEFING as written (for example "about 3.7 times \
its normal"); compute nothing and invent no figures, causes or comparisons. If the BRIEFING says \
a game is on sale, say so. No title, lists or emojis.

BRIEFING:
{brief}""",
}


def _num(x: float, lang: str, decimals: int = 0) -> str:
    text = f"{x:,.{decimals}f}"
    if lang == "es":  # 28.972 and 3,7
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return text


def _times(ratio: float, lang: str) -> str:
    x = round(ratio, 1)
    shown = _num(x, lang, 0 if x.is_integer() else 1)
    if lang == "es":
        return f"unas {shown} veces su nivel normal"
    return f"about {shown} times its normal"


def brief(data: dict, lang: str) -> str:
    """The head of each list as plain sentences in `lang`, for the model to copy from."""
    es = lang == "es"
    lines = [
        "Despegando (pico diario de jugadores de los últimos 7 días frente a su nivel normal):"
        if es
        else "Taking off (daily peak players over the last 7 days against their normal):"
    ]
    for g in data["rising"]["games"][: BRIEF_SIZE["rising"]]:
        a, b = _num(g["baseline"], lang), _num(g["recent"], lang)
        line = f"- {g['name']}: {_times(g['ratio'], lang)} " + (
            f"(de {a} a {b} jugadores)" if es else f"(from {a} to {b} players)"
        )
        if g.get("discount_pct"):
            pct = g["discount_pct"]
            line += (
                f"; rebajado un {pct} %, la subida puede deberse a la rebaja"
                if es
                else f"; on sale at {pct}% off, the jump may come from the sale"
            )
        if g.get("young"):
            line += "; poca historia" if es else "; little history"
        lines.append(line + ".")
    lines.append(
        "Estrenos (últimos 60 días) más jugados ahora:"
        if es
        else "Most played new releases (last 60 days) right now:"
    )
    for g in data["new_releases"][: BRIEF_SIZE["new_releases"]]:
        n = _num(g["players_now"], lang)
        lines.append(f"- {g['name']}: {n} " + ("jugadores." if es else "players."))
    lines.append("Más jugados ahora:" if es else "Most played right now:")
    for g in data["most_played"][: BRIEF_SIZE["most_played"]]:
        n = _num(g["players_now"], lang)
        lines.append(f"- {g['name']}: {n} " + ("jugadores." if es else "players."))
    return "\n".join(lines)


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


def check_summary(text: str, data: dict, brief_text: str) -> list[str]:
    """Problems that drop a summary: figures not in the data, or a list's leader left out."""
    problems = [f"unsupported figure {n}" for n in unsupported_numbers(text, [data, brief_text])]
    leaders = [data["rising"]["games"][:1], data["most_played"][:1]]
    for head in leaders:
        if head and head[0]["name"].lower() not in text.lower():
            problems.append(f"leaves out {head[0]['name']}")
    return problems


def summarize(llm: LLM, data: dict, lang: str) -> dict:
    """{'text': ..., 'problems': [...]}; text is empty when it fails the checks."""
    brief_text = brief(data, lang)
    try:
        reply = llm.chat([{"role": "user", "content": PROMPTS[lang].format(brief=brief_text)}])
    except LLMError as e:
        return {"text": "", "problems": [str(e)]}
    text = strip_thinking(reply.content)
    problems = check_summary(text, data, brief_text) if text else ["empty reply"]
    return {"text": "" if problems else text, "problems": problems}


def build(ctx: Context, llm: LLM | None) -> dict:
    report = {"facts": facts(ctx), "summary": {}, "model": None, "notes": []}
    if llm is not None:
        report["model"] = llm.profile.model
        for lang in LANGS:
            s = summarize(llm, report["facts"], lang)
            if s["text"]:
                report["summary"][lang] = s["text"]
            else:
                report["notes"].append(f"{lang} summary dropped: {'; '.join(s['problems'])}")
    return report


def write(report: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report['facts']['week']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    return path
