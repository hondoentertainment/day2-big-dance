"""Turns a season's results into the file the website reads."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from typing import Any

from bigdance import bracket
from bigdance.bracket import is_tournament
from bigdance.model import Game, Ratings, division_one, grade, normal_cdf, rate

DAYS_SHOWN = 7  # each way


@dataclass(frozen=True)
class Projected:
    game: Game
    margin: float


def rate_season(games: list[Game], prior: dict[str, float]) -> Ratings:
    return rate([g for g in games if g.margin is not None], division_one(games), prior)


def project_as_played(games: list[Game], prior: dict[str, float]) -> list[Projected]:
    """What the ratings said about every finished game that morning, before it was played."""
    teams = division_one(games)
    done: list[Game] = []
    out: list[Projected] = []
    for _, day in groupby((g for g in games if g.margin is not None), key=lambda g: g.date):
        today = list(day)
        ratings = rate(done, teams, prior)
        out += [Projected(g, m) for g in today if (m := ratings.margin(g)) is not None]
        done += today
    return out


def accuracy(projected: list[Projected]) -> dict[str, Any]:
    if not projected:
        return {"games": 0}
    errors = [p.margin - p.game.margin for p in projected]
    right = sum((p.margin > 0) == (p.game.margin > 0) for p in projected)
    return {
        "games": len(projected),
        "winners": right,
        "average_miss": round(sum(map(abs, errors)) / len(errors), 1),
        "sigma": round(math.sqrt(sum(e * e for e in errors) / len(errors)), 2),
    }


def grade_picks(log: list[dict[str, str]], games: list[Game]) -> dict[str, Any]:
    """The record of picks saved before tip-off, at the usual price of -110."""
    by_id = {g.id: g for g in games}
    results = {"win": 0, "loss": 0, "push": 0}
    for row in log:
        game = by_id.get(row["game_id"])
        if game and game.margin is not None:
            results[grade(row["side"], float(row["spread"]), game.margin)] += 1
    return {
        "since": min((r["date"] for r in log), default=None),
        "wins": results["win"],
        "losses": results["loss"],
        "pushes": results["push"],
        "units": round(results["win"] * 100 / 110 - results["loss"], 2),
    }


def build(
    today: date,
    season: int,
    games: list[Game],
    last_season: list[Game],
    two_ago: list[Game],
    log: list[dict[str, str]],
) -> dict[str, Any]:
    earlier = rate_season(two_ago, {}).teams
    before = rate_season(last_season, earlier)
    ratings = rate_season(games, before.teams)
    played = project_as_played(games, before.teams)
    last_played = project_as_played(last_season, earlier)
    this_year, last_year = accuracy(played), accuracy(last_played)
    # Early in the season there aren't enough games to measure the usual miss.
    sigma = this_year["sigma"] if this_year["games"] >= 500 else last_year.get("sigma", 12.0)

    names: dict[str, str] = {}
    wins: dict[str, list[int]] = {}
    for g in games:
        names |= {g.home_id: g.home, g.away_id: g.away}
        if g.margin is not None:
            wins.setdefault(g.home_id, [0, 0])[g.margin < 0] += 1
            wins.setdefault(g.away_id, [0, 0])[g.margin > 0] += 1

    first, last = (str(today + timedelta(days=d)) for d in (-DAYS_SHOWN, DAYS_SHOWN))
    # A played game keeps the projection it had that morning.
    margins = {p.game.id: p.margin for p in played}
    saved = {r["game_id"]: r for r in log}
    shown = []
    for g in games:
        if not first <= g.date <= last:
            continue
        margin = margins.get(g.id) if g.margin is not None else ratings.margin(g)
        if margin is None:
            continue
        row = {
            "id": g.id,
            "date": g.date,
            "tip": g.tip,
            "home": g.home,
            "away": g.away,
            "neutral": g.neutral,
            "note": g.note,
            "margin": round(margin, 1),
            "home_chance": round(normal_cdf(margin / sigma), 3),
            "home_score": g.home_score,
            "away_score": g.away_score,
        }
        if pick := saved.get(g.id):
            row |= {
                "spread": float(pick["spread"]),
                "pick": pick["side"],
                "cover_chance": float(pick["chance"]),
                "line_source": pick["source"],
            }
            if g.margin is not None:
                row["result"] = grade(pick["side"], float(pick["spread"]), g.margin)
        shown.append(row)

    ranked = sorted(ratings.teams.items(), key=lambda t: -t[1])
    return {
        "season": season,
        "built_on": str(today),
        "results_through": max((g.date for g in games if g.margin is not None), default=None),
        "sigma": sigma,
        "home_edge": round(ratings.home_edge, 1),
        "ratings": [
            {
                "rank": i,
                "team": names[t],
                "rating": round(r, 1),
                "wins": wins.get(t, [0, 0])[0],
                "losses": wins.get(t, [0, 0])[1],
            }
            for i, (t, r) in enumerate(ranked, 1)
        ],
        "record": {
            "this_season": this_year,
            "last_season": last_year,
            "last_tournament": accuracy([p for p in last_played if is_tournament(p.game)]),
            "picks": grade_picks(log, games),
        },
        "games": shown,
        "bracket": {"season": season} | bracket.build(season, games, ratings, sigma, names)
        if len(ratings.teams) >= bracket.SLOTS * 2
        else None,
    }
