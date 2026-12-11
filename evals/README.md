# Evals

The agent is measured against a fixed copy of the data, so its right answers do not change with
every collection.

| Path | What it is |
|---|---|
| `snapshot/` | The data the tools read, frozen on 2026-12-11 08:34 UTC (`horror-radar freeze`) |
| `youtube_fixture.json` | Invented videos for the YouTube questions: real YouTube data may not be stored |
| `questions.toml` | The question bank, with exact checks |
| `judge_cases.toml` | Answers labelled good or bad by hand, to measure the LLM judge |
| `results/` | Eval runs (`.md` report and `.json` with one row per answer) |
| `results/judge/` | Judge calibrations and judged runs |

## How a question is checked

A question does not store its expected answer. It names the tool call that holds it (`truth`)
and the fields that must appear in the answer (`name_paths`, `number_paths`), so the
expectation is always read from the snapshot. On top of that come regexes the answer must
match (`require`, for example a discount caveat) or must not match (`forbid`, for example a
take-off ratio written as a percentage, or YouTube views added up), and refusals for what the
data cannot answer (sales, wishlists, Twitch). `tests/test_agent_tools.py` checks every path
still resolves.

The exact checks catch wrong figures and missing caveats. The LLM judge catches what they
cannot see: a figure called by the wrong name, or a conclusion that contradicts its own figures.

## Runs

All with qwen3 8B (reasoning on) through Ollama on an Apple M4 with 16 GB; about 30 s per answer.

| Report | What it measured | Result |
|---|---|---|
| [20261211-1421-local](results/20261211-1421-local.md) | First run, 36 × 1 | 78%¹ |
| [20261211-1441-local](results/20261211-1441-local.md) | After fixing the prompt: keep tool defaults, explicit answer language, no headings | 92%¹ |
| [20261211-1550-local](results/20261211-1550-local.md) | After clearer tool descriptions (`compare` for named games), 36 × 3 | 98%² |

¹ Some failures were the checker's, not the agent's: valid refusals the pattern did not know
("do not track wishlist data", "could not be found in the catalog", "No se tiene acceso a
datos de Twitch"), and declining to add YouTube views up when the check wanted a figure. With
the checker fixed, the first two runs score 89% and 92%; the saved reports are kept as they ran.
In the first run, three Spanish questions got English answers; telling the model the language
explicitly fixed all of them.

² 99% (107/108) with the checker fixed again (an answer that said "YouTube prohibits aggregating
views" was refused by a too-narrow pattern). The one real failure: asked whether Mouthwashing is
taking off, the agent looked it up in the rising list instead of asking for its details, gave
no ratio and guessed a cause.

## Judge

| Report | What it measured | Result |
|---|---|---|
| [calibration](results/judge/20261211-1442-judge-calibration-local.md) | 20 hand-labelled answers, qwen3 8B with reasoning | **90%** agreement, 8/10 bad caught, 0/10 false alarms |
| [judged run](results/judge/20261211-1550-judged-local.md) | The 93 non-refusal answers of the 36 × 3 run | 97% pass both the exact checks and the judge |

The judge missed a jump on a 90% sale presented as organic growth, and views added up because the
question asked for a sum (the exact checks catch that one). In the judged run it caught one
mislabelled figure the exact checks cannot see: "66 jugadores ahora" for a game with 45 players
now (66 was its recent daily peak). For comparison, the same judge model agreed 75% with the hand
labels in football-analyst.

## How to run

```bash
scripts/with_ollama.sh uv run horror-radar eval                       # whole bank, ~40 min
scripts/with_ollama.sh uv run horror-radar eval --only rising,coverage
uv run horror-radar eval --rescore evals/results/traces/<day>.jsonl   # re-score, no model
scripts/with_ollama.sh uv run horror-radar judge                      # calibrate the judge
scripts/with_ollama.sh uv run horror-radar judge --results evals/results/<run>.json
uv run horror-radar freeze                                            # new snapshot (then
                                                                      # review the questions)
```
