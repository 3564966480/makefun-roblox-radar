#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads ONE JSON snapshot of Roblox game records from stdin and writes a
ranked shortlist of game ids to stdout, one id per line, at most 20 lines.

Input: a JSON list of game objects, or an object with a "games" list.
Each game carries (field names may vary; sensible aliases are accepted):
  id, name, creator, total visits, favorites, average session length,
  days since release, and the last two weeks of daily visits.

Only games with total visits BELOW 25,000 may appear in the output.

Ranking idea: a breakout is a game whose daily visits are *sustainably*
climbing, not one carried by a single viral day. The score rewards
recent-week growth over the prior week, a positive trend slope, a healthy
favorites/visits ratio, longer average sessions, and recent release, and
it penalises single-day spikes. A conservative score threshold keeps
quiet weeks short (or empty) instead of ranking everything high.

Standard library only. No network, no randomness, no timestamps:
identical input bytes always produce byte-identical output.
"""

import json
import math
import sys

MAX_VISITS = 25000
MAX_OUTPUT = 20
# A game must clear this score to be listed at all. Keeps quiet weeks
# (where nothing looks like a breakout) short or empty.
SCORE_THRESHOLD = 0.45

# Component weights; they sum to 1.0 before the spike multiplier.
W_GROWTH = 0.30       # recent week vs prior week, spike-adjusted
W_SLOPE = 0.15        # least-squares trend over the daily series
W_FAVORITES = 0.15    # favorites / visits ratio
W_SESSION = 0.15      # average session length
W_RECENCY = 0.10      # days since release (newer is better)
W_BASE = 0.15         # baseline level of recent daily visits


def _first(d, names, default=None):
    """Return the first present, non-None value among alias names."""
    for name in names:
        if isinstance(d, dict) and d.get(name) is not None:
            return d[name]
    return default


def _to_float(value, default=0.0):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def _to_int(value, default=0):
    return int(_to_float(value, float(default)))


def _clean_daily(raw):
    """Return a list of non-negative daily visit counts (floats).

    Tolerates missing/short/malformed arrays: non-numeric entries are
    dropped, negatives are clamped to 0, and a list shorter than 14
    days is used as-is (a brand-new game simply has less history).
    """
    if not isinstance(raw, (list, tuple)):
        return []
    cleaned = []
    for value in raw:
        number = _to_float(value, None)
        if number is None:
            continue
        cleaned.append(max(0.0, number))
    return cleaned


def _clamp01(value):
    return max(0.0, min(1.0, value))


def _slope(values):
    """Least-squares slope of `values` against day index, normalised
    by the series mean so it is scale-free. Returns 0 for flat/short
    series."""
    n = len(values)
    if n < 3:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    if mean_y <= 0:
        return 0.0
    num = sum((i - mean_x) * (v - mean_y) for i, v in enumerate(values))
    den = sum((i - mean_x) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return (num / den) / mean_y


def score_game(game):
    """Score one eligible game. Returns None if it must be excluded
    (ineligible or below the breakout threshold)."""
    game_id = _first(game, ("id", "game_id", "universe_id", "place_id"))
    if game_id is None:
        return None
    game_id = str(game_id)

    visits = _to_float(
        _first(game, ("total_visits", "visits", "visit_count", "totalVisits"))
    )
    if visits <= 0 or visits >= MAX_VISITS:
        return None

    favorites = _to_float(
        _first(game, ("favorites", "favorite_count", "favourites",
                      "favoriteCount"))
    )
    session = _to_float(
        _first(game, ("avg_session_length", "session_length",
                      "average_session_length", "avg_session_minutes",
                      "session_minutes"))
    )
    days_old = _to_float(
        _first(game, ("days_since_release", "age_days", "days_old",
                      "age", "days_since_created"))
    )
    daily = _clean_daily(
        _first(game, ("daily_visits", "visits_history", "daily",
                      "daily_visits_history", "visits_by_day"))
    )

    # --- weekly growth, raw and spike-adjusted -------------------------
    if len(daily) >= 14:
        prior = daily[:7]
        recent = daily[7:]
    elif len(daily) >= 2:
        half = len(daily) // 2
        prior = daily[:half]
        recent = daily[half:]
    else:
        prior, recent = [], daily

    prior_total = sum(prior)
    recent_total = sum(recent)

    if prior_total > 0:
        growth = recent_total / prior_total
    elif recent_total > 0:
        # No prior-week traffic but recent traffic: genuine new traction.
        growth = 2.0
    else:
        growth = 1.0
    growth_component = _clamp01(math.log2(max(growth, 0.25)) / 1.5 + 0.35)
    # log2(growth): 1.0x (flat) -> 0.35, 1.5x -> ~0.74, 2.0x -> 1.0.
    # Flat traffic must not earn a middling growth score: in the first
    # test run a perfectly flat game scored 0.42, only 0.03 below the
    # threshold, which is too thin a margin for the hidden quiet weeks.

    # --- spike penalty ---------------------------------------------------
    # Share of the whole 14-day total carried by the single biggest day.
    total_daily = sum(daily)
    spike_share = (max(daily) / total_daily) if total_daily > 0 else 0.0
    if spike_share > 0.35:
        # A game carried by one day is not a breakout, however big the day.
        spike_multiplier = max(0.15, 1.0 - (spike_share - 0.35) * 2.0)
    else:
        spike_multiplier = 1.0

    # --- trend slope ------------------------------------------------------
    slope_component = _clamp01(0.5 + _slope(daily) * 4.0)

    # --- favorites ratio --------------------------------------------------
    fav_ratio = favorites / visits if visits > 0 else 0.0
    # A ~5% favorite rate is healthy; more adds little.
    fav_component = _clamp01(fav_ratio / 0.05)

    # --- session length ---------------------------------------------------
    # Sessions are usually given in minutes; ~15 min is a strong session.
    session_component = _clamp01(session / 15.0)

    # --- recency -----------------------------------------------------------
    # Newer releases get more credit; the benefit fades over ~60 days.
    recency_component = 1.0 / (1.0 + max(days_old, 0.0) / 30.0)

    # --- baseline recent level ---------------------------------------------
    recent_mean = (recent_total / len(recent)) if recent else 0.0
    base_component = _clamp01(recent_mean / 500.0)

    score = (
        W_GROWTH * growth_component
        + W_SLOPE * slope_component
        + W_FAVORITES * fav_component
        + W_SESSION * session_component
        + W_RECENCY * recency_component
        + W_BASE * base_component
    ) * spike_multiplier

    # Confidence discount for thin history: a brand-new game with only
    # a few days of daily visits can show a steep-looking ratio from two
    # lucky days. In the first test run a 4-day-old game ranked second
    # on that thin evidence; discount it toward 0.7 so sustained
    # 14-day growers always outrank short-history blips.
    history_days = len(daily)
    if history_days < 14:
        confidence = 0.7 + 0.3 * (history_days / 14.0)
        score *= confidence

    if score < SCORE_THRESHOLD:
        return None
    return (game_id, score)


def rank_games(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    if isinstance(snapshot, dict):
        games = snapshot.get("games") or snapshot.get("data") or []
    elif isinstance(snapshot, list):
        games = snapshot
    else:
        games = []
    if not isinstance(games, list):
        games = []

    scored = []
    for game in games:
        if not isinstance(game, dict):
            continue
        result = score_game(game)
        if result is not None:
            scored.append(result)

    # Highest score first; game id breaks ties so output is deterministic.
    scored.sort(key=lambda item: (-item[1], item[0]))
    return [game_id for game_id, _ in scored[:MAX_OUTPUT]]


def main():
    try:
        snapshot = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    for game_id in rank_games(snapshot):
        sys.stdout.write(game_id + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
