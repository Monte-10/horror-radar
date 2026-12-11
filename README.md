# horror-radar

Tracks Steam horror games every 6 hours to spot the ones taking off before anyone covers them.

A scheduled GitHub Actions workflow polls the current player count of every game in a curated
horror catalog and commits the numbers to this repository (the
[git-scraping](https://simonwillison.net/2020/Oct/9/git-scraping/) pattern). The history is
plain Parquet and CSV, queryable with DuckDB, and costs nothing to run.

Four phases:

1. **Catalog and collection**: which games count as horror, players every 6 h, review
   counts daily, alerts when a run breaks.
2. **Take-off signal**: each game against its own recent normal, with a minimum-players
   floor, backtested on the last 30 days ([docs/signal.md](docs/signal.md)). The website
   lets you move the thresholds.
3. **YouTube**: each day, the most-viewed videos of the last 7 days for the games taking off
   and the most-played new releases, shown next to each game so coverage gaps are visible.
4. **Agent**: a local model (Ollama, no API key, no cost) that answers questions with tools
   over this data, measured with a question bank and an LLM judge, and a weekly report written
   by the same model in GitHub Actions.

## How it works

```
 daily 03:41 UTC   refresh-catalog                  ~every 6 h   collect-players
 ┌─────────────────────────────────────────┐         ┌──────────────────────────────────┐
 │ Steam store search, tag Horror, games   │         │ data/catalog.csv                 │
 │ SteamSpy horror tags (cross-check)      │         │   → GetNumberOfCurrentPlayers    │
 │   → rules (docs/catalog-rules.md)       │         │     for each game                │
 │   → data/catalog.csv                    │ ──────► │   → data/players/dt=…/HHMM.parquet│
 │   → data/reviews/dt=….parquet           │         │   → data/runs.csv                │
 └─────────────────────────────────────────┘         └──────────────────────────────────┘
        both commit data/ to main; a failed or thin run opens a GitHub issue
```

**Catalog.** About 24,600 Steam games carry the Horror tag. The catalog keeps the released
games whose top-voted store tags put horror in the first 5, that have at least 50 store reviews
or came out in the last 60 days, minus demos, soundtracks, bundles, adult-only games and a
manual deny list.
Every decision is recorded with the rule that made it. The rules, their order and the
reasoning are in [docs/catalog-rules.md](docs/catalog-rules.md); the manual overrides are
[config/allowlist.csv](config/allowlist.csv) and [config/denylist.csv](config/denylist.csv).

**Players.** About every 6 hours, one call per catalog game to the Steam Web API. Each run
writes one new Parquet file and never rewrites an old one, so git stores each snapshot once.
GitHub's scheduler is best-effort: in the first two days it triggered 3 of the 8 expected
6-hourly runs, hours late, and one of those never started; even the hourly schedule only
lands every 8 to 16 hours. So the workflow fires every hour
and the collector skips unless the last snapshot is at least 5 hours old. Snapshot times are therefore irregular; use `ts`,
not the file name, as the time of a count.

**Reviews.** Once a day, the review count and percentage shown in the store search results,
plus SteamSpy's all-language positive and negative counts for the games SteamSpy knows.

**Take-off signal.** For each game, the highest player count seen in each 24-hour window;
the mean of the last few days against the same weekdays in the two weeks before (weekends
lift almost every game), with a floor of players so that 2 → 8 is not a take-off. `horror-radar rising` lists the games that pass,
`horror-radar backtest` replays the signal over the stored history. The formula, the
defaults and what the backtest showed are in [docs/signal.md](docs/signal.md).

**YouTube.** Once a day (`youtube` workflow), up to 80 searches with the YouTube Data API
(100 quota units each, out of 10,000 free a day): for the games taking off, then the
most-played new releases, the most-viewed videos of the last 7 days whose title names the
game. YouTube's [API policies](https://developers.google.com/youtube/terms/developer-policies)
allow keeping its data for at most 30 days and forbid derived metrics, so the result is never
committed: it is a workflow artifact that expires after 7 days, the site build picks up the
newest one, and the site shows YouTube's own values per video (no summed views, no counts, no
channel rankings). The key is a repository secret, sent in a request header.

**Agent.** `horror-radar ask "..."` sends a question to a local model (qwen3 8B through
Ollama's OpenAI-compatible API) with six tools: `top_rising`, `most_played`, `game_details`,
`compare`, `coverage` (YouTube) and `find_game`. Each tool result carries notes on what its
figures mean, so the model calls a ratio a ratio and not a growth percentage. After the model
answers, a grounding check looks for figures that appear in no tool result; the model gets one
chance to fix them, and any left are flagged. The design comes from
[football-analyst](https://github.com/Monte-10/football-analyst).

**Evals.** A bank of questions answered against a frozen copy of the data
([evals/](evals/README.md)). Expected names and figures are read from the snapshot through the
tools, never typed by hand; regexes require caveats (a discount behind a jump) and forbid known
mistakes (a ratio as a percentage, YouTube views added up). An LLM judge, calibrated on
hand-labelled answers, grades what the exact checks cannot see.

**Weekly report.** Every Monday (`weekly` workflow) the tools compute the week's lists: games
taking off over 7 days, most-played new releases, most played. A model running on the Actions
runner itself (Ollama as a service container, CPU only) writes a short summary in Spanish and
English. The grounding check runs on it, and a summary with figures that are not in the lists
is dropped (the report still ships, without it). Reports are committed to `data/reports/` and
shown on the site; they hold Steam data only.

**Alerts.** A run fails, and opens (or comments on) a GitHub issue labelled
`collector-alert`, when more than 10% of the requests fail, when fewer than 70% of the usual
number of games answer (compared with the median of the previous 8 runs), or when a catalog
rebuild would shrink the catalog by more than 30%. In that last case the old catalog is kept.
Whatever was collected is committed before the run fails. Runs that never happen cannot fail,
so a players run that follows a gap of more than 24 hours also raises an alert, and the daily
catalog job checks the same thing (`horror-radar freshness`) from its own schedule. The limit
was 12 hours at first, but GitHub fires the hourly schedule only every 8 to 16 hours in
practice, so that only produced false alarms.

## Website

**https://monte-10.github.io/horror-radar/** shows the radar (games taking off, with the
thresholds on buttons you can move; most played; new releases to watch), the searchable catalog and a page per game with its player and review
curves, in Spanish and English. It is a static site in [`web/`](web) (React, Vite, Tailwind,
Recharts): `horror-radar export-site` turns the Parquet files into small JSON files, and the
`site` workflow builds and publishes it to GitHub Pages whenever a collector commits new data.
The JSON is generated at build time and never committed.

```bash
uv run horror-radar export-site      # writes web/public/data
cd web && npm install && npm run dev
```

## Data

| Path | What | Written |
|------|------|---------|
| `data/catalog.csv` | the games tracked, with the rule that let each in | daily |
| `data/catalog_excluded.csv` | notable games left out, with the rule that left them out | daily |
| `data/catalog_summary.json` | counts per rule for the last build | daily |
| `data/tags.csv` | Steam tag id to name | daily |
| `data/reviews/dt=YYYY-MM-DD.parquet` | `appid, reviews_total, reviews_pct_positive, steamspy_positive, steamspy_negative` | daily |
| `data/players/dt=YYYY-MM-DD/HHMM.parquet` | `ts, appid, players` (`players` is null when Steam has no count) | every 6 h |
| `data/runs.csv` | one line per run: expected, answered, no data, failed, seconds | every run |
| `data/backfill/steamcharts.parquet` | `ts, appid, players, kind`: SteamCharts history before our first snapshot | once |
| `data/reports/YYYY-Www.json` | the weekly report: lists of the week and the model's summary (Steam data only) | weekly |

From 2026-12-10 the review files also carry `discount` (the store's % off that day) and
`steamspy_ccu` (SteamSpy's peak concurrent players the day before, for the few hundred games
its horror tag lists include), a check on the peaks our 6-hourly snapshots miss.

Query it with the built-in DuckDB views (`catalog`, `players`, `reviews`, `runs`, and
`history`, which is `players` preceded by the SteamCharts backfill):

```bash
uv run horror-radar query "
  SELECT c.name, p.players
  FROM players p JOIN catalog c USING (appid)
  WHERE p.ts = (SELECT max(ts) FROM players)
  ORDER BY p.players DESC LIMIT 20"
```

Or straight from DuckDB, without this package:

```sql
SELECT appid, ts, players
FROM read_parquet('data/players/*/*.parquet', hive_partitioning = true)
WHERE appid = 739630 ORDER BY ts;
```

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) and Python 3.13 (uv installs it).

```bash
uv sync
uv run pytest -q
uv run horror-radar catalog --max-pages 2   # try the store crawl; writes nothing
uv run horror-radar catalog                 # full rebuild, ~10 minutes (about 250 store pages)
uv run horror-radar players --limit 50      # first 50 catalog games; writes nothing
uv run horror-radar players                 # every catalog game, a few minutes
uv run horror-radar rising                  # games taking off now, with the numbers
uv run horror-radar rising --window 1 --min-players 200 --new
uv run horror-radar backtest                # replay the signal over the last 30 days
uv run horror-radar youtube                 # needs YOUTUBE_API_KEY (environment or .env)
uv run horror-radar weekly --no-summary     # this week's report, lists only
```

The agent needs [Ollama](https://ollama.com) and a model:

```bash
ollama pull qwen3:8b && ollama create qwen3-8b-16k -f ollama/qwen3-8b-16k.Modelfile
scripts/with_ollama.sh uv run horror-radar ask "¿Qué juegos de terror están despegando?"
scripts/with_ollama.sh uv run horror-radar eval            # the question bank, ~40 min
```

`scripts/with_ollama.sh` starts Ollama only for that command and stops it afterwards.

## Sources and attribution

- **Steam** (Valve Corporation): store search results and the Steam Web API
  `ISteamUserStats/GetNumberOfCurrentPlayers` and `IStoreService/GetTagList`. Used without an
  API key and within the [Steam Web API Terms of Use](https://steamcommunity.com/dev/apiterms).
  This project is not affiliated with or endorsed by Valve. Steam and the game names are
  trademarks of their owners.
- **SteamSpy** ([steamspy.com](https://steamspy.com/), by Sergey Galyonkin): the lists for
  the four horror tags, owners estimates and all-language review counts. Data from SteamSpy.
- **YouTube** (YouTube Data API v3, through YouTube API Services): see above. Using the site's
  YouTube data means agreeing to the [YouTube Terms of Service](https://www.youtube.com/t/terms);
  the [Google Privacy Policy](https://policies.google.com/privacy) applies. The site itself
  collects nothing from visitors.
- **SteamCharts** ([steamcharts.com](https://steamcharts.com/)): player history for the
  days before our first snapshot (about 30), downloaded once (`horror-radar backfill`, one request every
  2 seconds, answers cached so nothing is fetched twice) so the take-off signal had a
  baseline from day one. SteamCharts publishes no API terms; the collectors never call it.

## Limits and caveats

- **Request budget.** The Steam Web API allows 100,000 calls a day; four runs over a catalog
  of a few thousand games use well under a fifth of that. The client keeps at least 1.5 s
  between store requests and 1.1 s between SteamSpy requests (SteamSpy asks for at most one
  per second), retries 429 and 5xx with exponential backoff and jitter, and sends a
  `User-Agent` that points back to this repository.
- **The store search is not a documented API.** Its HTML can change without notice. The tests
  pin the parser to real rows in `tests/fixtures/`, and the catalog guard refuses a rebuild
  that loses more than 30% of the games.
- **Review counts are language-filtered.** The store search shows the count for the store's
  English-language view, not the all-language total: *Dead by Daylight* showed 267,142 there
  against roughly 684,000 in SteamSpy on 2026-12-07. Fine for growth, wrong as an absolute.
  The per-game `appreviews` endpoint, which gives all-language totals, redirected every request
  to the store home page when this was built, so it is not used.
- **Player counts are instantaneous.** A snapshot every 6 hours misses intraday peaks; a game
  that peaks between snapshots looks smaller than it is.
- **SteamSpy is noisy, lags and is flaky.** It is only a cross-check, never a source of
  catalog entries. On 2026-12-07 its `Horror` tag list answered `{}` for hours while the
  other horror tags answered normally, so the four tags are fetched separately and merged,
  and the catalog is still built (without the cross-check) if all of them come back empty.

### Scheduled workflows stop after 60 days without activity

GitHub disables scheduled workflows in a public repository after 60 days with no repository
activity. The collectors commit data several times a day, which should count as activity, but
if the repository ever goes quiet (for example, because the collectors broke and nobody fixed
them), the schedules stop silently. To restart them, open the **Actions** tab, pick the
workflow and select **Enable workflow**, or run it once with **Run workflow** (both workflows
accept `workflow_dispatch`).

## License

Code under the [MIT License](LICENSE). The collected data comes from Steam and SteamSpy and
stays subject to their terms.
