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

| Report | What it measured | Result |
|---|---|---|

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
