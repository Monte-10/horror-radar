# Catalog rules

Steam has about 24,600 games carrying the Horror tag. Most are tiny, unreleased, or games where
horror is a side flavour (a battle royale with a zombie mode). The catalog is the subset worth
polling every 6 hours. The rules live in [`config/catalog.toml`](../config/catalog.toml) and the
code that applies them in [`src/horror_radar/catalog.py`](../src/horror_radar/catalog.py).

## Where candidates come from

1. **Steam store search, Horror tag, category Games** (`tags=1667&category1=998`). The
   `infinite=1` flavour returns the store's own HTML rows. Each row has the appid, the name,
   the release date, the review summary and the game's **7 most-voted tags in vote order**.
   Category 998 already leaves out DLC, soundtracks, demos, videos and software.
2. **SteamSpy, the same four horror tags** (`request=tag&tag=...`, merged). Several hundred games with owners estimates
   and all-language review totals. It is noisy (PUBG and Apex Legends come first), so it never
   adds a game by itself. It is a cross-check: the catalog records `in_steamspy`, and SteamSpy
   games the store rules turned away are listed in `data/catalog_excluded.csv` so you can see
   the disagreement.

## Rules, in the order they are applied

The first rule that matches decides. Each catalog row records which one in `reason`.

| # | Rule | Outcome | Why |
|---|------|---------|-----|
| 1 | appid is in `config/denylist.csv` | out: `denylist` | manual override |
| 2 | appid is in `config/allowlist.csv` | in: `allowlist` | manual override, even if the store search does not return it |
| 3 | the row is a bundle or package, not one app | out: `not_a_single_game` | no single player count |
| 4 | the name matches a pattern in `name_deny_patterns` (demo, playtest, soundtrack, OST, DLC, season pass, dedicated server, ...) | out: `non_game_name` | some non-games are still filed as games |
| 5 | the top tags include Hentai (9130), or Steam marks it "Adult Only Sexual Content" (descriptor 3) | out: `adult_content` | the site is public, and these games draw idle bots that inflate player counts (one showed 90,700 "players" the day after release) |
| 6 | no horror tag (Horror, Psychological Horror, Survival Horror, Lovecraftian) within the top `max_horror_rank` (5) store tags | out: `horror_marginal` | horror is not what the game is about |
| 7 | no release date yet, or a future one | out: `unreleased` | nobody can be playing it |
| 8 | store review count >= `min_reviews` (50) | in: `established` | big enough for a player count to mean something |
| 9 | released within `new_release_days` (60) | in: `new_release` | breakouts start small: track new games from day one |
| 10 | anything else | out: `below_size_floor` | old and small |

The rules are pure functions of the source data, so the catalog is rebuilt from scratch every
day. A game moves in when it crosses the review floor and out when its new-release window ends
without reaching it. `first_seen` keeps the date a game first entered the catalog.

### Choices worth challenging

- **Tag rank 5 of 7.** On the 2026-12-07 crawl, rank 5 still keeps *Inscryption* (Horror
  5th) and *Buckshot Roulette* (Horror 4th), and rank 6 or 7 is where *Resident Evil 5*,
  *The Last of Us Part II*, *Darkest Dungeon* and *Dead Island 2* sit: horror-flavoured, not
  horror games. Among released games with 50+ reviews, moving the limit from 5 to 7 adds about
  550 games; moving it to 3 drops about 800.
- **Review floor of 50.** The store count is the one the store shows to an English-language
  visitor, not the all-language total (see the README). 50 there means a few hundred sales.
- **60-day window.** Indie horror breakouts (a streamer picks it up, it spreads) tend to happen
  in the first weeks. Phase 2 checks this window against known breakouts.

- **Adult content by tag and descriptor, not by "Sexual Content".** Players vote "Sexual
  Content" and "Nudity" onto real horror games (*DEVOUR* has "Sexual Content" in its top 7),
  so those tags are not used. Only Hentai and Steam's own adult-only descriptor are.

## The manual lists

`config/allowlist.csv` and `config/denylist.csv` have one row per game:

```csv
appid,name,note
123456,Some Game,horror at heart but players vote Horror below rank 5
```

The deny list's third column is `reason`. The lists win over every rule. Allowlisted games
that the store search no longer returns are still tracked and listed under
`allowlist_missing_from_store` in `data/catalog_summary.json`, so a typo does not go unnoticed.

## What gets written

- `data/catalog.csv`: the games we track. Stable columns only (no review counts), so the daily
  diff shows real changes: games entering or leaving, tag ranks moving.
- `data/catalog_excluded.csv`: excluded games worth a second look, meaning anything SteamSpy
  calls horror, plus games with at least `min_reviews` reviews that a rule other than the size
  floor turned away. The other ~20,000 are only counted.
- `data/catalog_summary.json`: counts per rule.
