# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/3564966480/makefun-roblox-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/3564966480/makefun-roblox-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

> **Status: NOT SUBMITTED — prepared entry only, awaiting the user's confirmation.**

Entry for the make.fun bounty ["Undervisited Radar: Rank the Next Roblox Breakout"](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) ($500, 15 places paid, ends Sun 6 Dec 2026 20:00 UTC / Mon 7 Dec 2026 04:00 CST).

## What the program does

`main.py` reads ONE JSON snapshot of Roblox game records from stdin and
writes a ranked shortlist of game ids to stdout — one id per line, at most
20 lines. It ranks the games under 25,000 total visits most likely to pass
100,000 visits within the following month.

- Input: a JSON list of game objects, or an object with a `"games"` list.
  Each game carries name, creator, total visits, favorites, average
  session length, days since release, and the last two weeks of daily
  visits. Field names may vary — sensible aliases are accepted
  (`id` / `game_id` / `universe_id`, `visits` / `total_visits`,
  `favorites` / `favorite_count`, `avg_session_length` /
  `session_length` / `avg_session_minutes`, `days_since_release` /
  `age_days`, `daily_visits` / `visits_history` / `daily`).
- Eligibility is a hard rule: only games with total visits **below
  25,000** can appear. A game at or above 25,000 visits never appears,
  however strong it looks.
- Python 3.13, standard library only. No network, no randomness, no
  timestamps — the same input bytes always produce byte-identical
  output. Malformed input, missing fields, empty snapshots and
  all-ineligible snapshots all exit 0 with no output (or a short list).

## The ranking idea

A breakout is a game whose daily visits are *sustainably* climbing, not
one carried by a single viral day. Each eligible game gets a score from
six components (weights sum to 1.0):

| Component | Weight | What it measures |
| --- | --- | --- |
| Weekly growth | 0.30 | Recent-week daily visits vs prior week (log-scaled; flat = low) |
| Trend slope | 0.15 | Least-squares slope of the 14-day series, scale-free |
| Favorites ratio | 0.15 | favorites / visits; ~5% is healthy, more adds little |
| Session length | 0.15 | Average session minutes; ~15 min is strong |
| Recency | 0.10 | Newer releases score higher, fading over ~60 days |
| Recent level | 0.15 | Mean recent daily visits (up to 500/day) |

Two penalties keep the list honest:

- **Spike penalty:** if the single biggest day carries more than 35% of
  the 14-day total, the score is multiplied down (to as low as 0.15×).
  A game carried by one spike ranks low or drops out entirely.
- **Thin-history discount:** games with fewer than 14 days of daily
  visits are discounted toward 0.7×, so a 4-day blip cannot outrank a
  sustained 14-day grower.

Finally, a **conservative threshold (0.45)**: games below it are left
out. On a quiet week where nothing looks like a breakout, the program
outputs a short list — or nothing — rather than ranking everything
high. Ties break on game id, so output is deterministic.

## How to run it

```bash
cat snapshot.json | python3 main.py
```

## Files

- `main.py` — the entry program.
- `test_snapshot.json` — synthetic test snapshot: a steady grower, a
  one-day spiker, a flat game, a game above 25k visits, and a brand-new
  game (4 days of history).
- `LICENSE` — MIT license.

## Verification

Tested locally on Python 3.12.3 (no Python 3.13 interpreter is installed
in this environment; the code uses only standard-library features
compatible with 3.13). Two write/edit passes were made: after the first
test run the growth component was recentered (flat 1.0× growth now
scores 0.35 instead of 0.50 — the flat test game had scored 0.42, only
0.03 below the threshold) and a thin-history confidence discount was
added (the 4-day-old test game had ranked second on very thin evidence).

Commands run (from `~/workspace/make-fun/roblox-radar/`):

```bash
cat test_snapshot.json | python3 main.py
cat test_snapshot.json | python3 main.py | sha256sum   # run twice
python3 -m py_compile main.py
echo '[]' | python3 main.py                              # empty snapshot
echo '{"games":[]}' | python3 main.py                     # empty object
echo 'not json' | python3 main.py                         # malformed input
echo '{"games":[{"id":"x","total_visits":30000}]}' | python3 main.py
```

Results (after the revision pass):

- Test snapshot output:
  ```
  grower-steady
  brand-new-game
  ```
  Per-game scores: `grower-steady` 0.911 (ranked first), `brand-new-game`
  0.537 (discounted from 0.83 by the thin-history factor, still second),
  `spiker-one-day`, `flat-game` and `too-big-game` all below threshold /
  ineligible and excluded.
- The steady grower ranks first; the one-day spiker (one 3,000-visit day
  in an otherwise ~55/day game) ranks low — excluded entirely; the game
  with 40,000 visits never appears; the flat game never appears.
- Determinism: two runs on the test snapshot both hash to
  `sha256 aa4a968558e53ba6a0b3a251a533f6d94bdfb53a0cf10c05f8dff6134865e12f`.
- Alias/list input check (same games as a bare JSON list with alternate
  field names) produces the identical two-line output.
- Edge cases: empty list, empty object, malformed JSON, and an
  all-ineligible snapshot all produce no output and exit 0.
- `python3 -m py_compile main.py` passes.
