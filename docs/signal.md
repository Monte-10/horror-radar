# The take-off signal

Which horror games are being played much more than *their own* recent normal? Comparing
games with each other is useless here: 300 players is a breakout for a small indie game and a
bad hour for *Dead by Daylight*. So each game is compared only with itself.

Code: [`src/horror_radar/signal.py`](../src/horror_radar/signal.py), and the same formula in
[`web/src/signal.ts`](../web/src/signal.ts) so the website can re-rank as you move the
filters. Both run the cases in
[`tests/fixtures/signal_cases.json`](../tests/fixtures/signal_cases.json).

## The formula

1. **One number per day.** For each 24-hour window counted back from the latest snapshot,
   the highest player count seen in it. Players swing by 2× between night and evening; the
   daily highest is far steadier than any single snapshot.
2. **Now**: the mean of the last `window` days (default 3).
3. **Normal**: for each of those days, the median of the *same weekday* in the previous
   `baseline_days / 7` weeks (default 2), then the mean of those.
4. **Growth** = (now + 10) / (normal + 10). The +10 keeps 2 → 8 players from reading as ×4.
5. A game passes with now ≥ `min_players` (default 50) and growth ≥ `min_ratio`
   (default ×1.5). Games that pass are ranked by growth.

A result built on fewer than 3 reference days is marked *young* (little history); it still
counts, because a new release taking off is exactly what the radar is for, but the website
says the comparison is shaky.

## Why the same weekday

The first version compared the window with the plain median of the 14 days before. The
backtest showed that every Friday-to-Monday window looked like a take-off: weekends lift
most games by ×1.3–×1.5, so on Mondays 33–36 games passed against 11–17 midweek, with
*Lethal Company*, *Mouthwashing* and *Resident Evil Requiem* among them.

Replaying the last two weeks with each variant (defaults otherwise):

| Baseline | Games passing per day (mean, sd) | Take-offs flagged | Held a week later |
|---|---|---|---|
| median of the 14 days before, 3-day window | 20.6, sd 7.7 | 77 | 35 of 44 (80%) |
| median of the 14 days before, 7-day window | 23.1, sd 4.1 | 45 | 27 of 30 (90%) |
| median of all same-weekday days, 3-day window | 21.0, sd 4.0 | 61 | 32 of 36 (89%) |
| **per-day same-weekday median, 3-day window** | **19.0, sd 3.6** | **56** | **31 of 33 (94%)** |

A 7-day window cancels the weekly cycle too, but it reacts a week late; the per-day
same-weekday baseline keeps the 3-day window and is the steadiest. Its weakness: with two
reference weeks, the median of two values is their mean, so one odd week (a sale) moves it.
With more history, `baseline_days = 21` makes the median robust again.

## The backtest

`horror-radar backtest` replays the signal as if each past day were today, and for every game
that *started* passing on a day, checks the mean of the 7 days after: **held** if it is still
≥ ×1.25 the baseline, **faded** otherwise.

Run on 2026-12-09 over 4,138 games:

- 56 take-offs flagged between 26 November and 9 December; 33 have a full week after them, and
  31 of those held.
- **That 94% is flattering.** Most flags in the first week came from Steam's autumn sale
  (late November to 2 December): old games such as *Dead Space*, *Alice: Madness Returns* and
  *Manhunt* jumped together, and "held" mostly means the sale lasted a week. Only flags after
  the sale are a clean test, and so far one has a week behind it: *Subnautica 2* on
  2 December, 3,160 → 12,796 players, still ×6.2 a week later.
- The game's discount is recorded from 10 December 2026, and the radar marks games on sale,
  so future sale bumps can be told apart. Past ones cannot.

### What it cannot test yet

Known breakouts such as *Lethal Company* (October 2023) or *R.E.P.O.* (February 2025) are
outside the history we have. SteamCharts keeps hourly data for about 30 days and only monthly
averages beyond that; its daily points for days 30–60 are daily peaks (about 1.2× the highest
of the hourly samples), not comparable with our snapshots, so they are not used. The useful
backtest grows by a day every day the collector runs: rerun it in a few weeks.

## The history behind it

Our own snapshots start on 7 December 2026. To give every game a baseline from day one,
`horror-radar backfill` downloaded SteamCharts' recent history once (one request every 2 s,
cached; 3,490 of 4,138 games had data, the rest are too new or too small for SteamCharts).
From its hourly points it keeps the first one in each 6-hour block, so it is sampled the way
our collector samples; taking the block's highest instead would sit above our snapshots and
make every game look like it was falling once our data took over. The `history` view in
DuckDB uses SteamCharts only before our first snapshot, so the two never overlap.

## Reproduce

```bash
uv run horror-radar rising                       # today's list, with the numbers
uv run horror-radar rising --window 1 --min-players 200 --new
uv run horror-radar backtest                     # the replay above
uv run horror-radar backtest --min-ratio 2 --held 1.5
```
