"""Team ratings from game results, and what they say about a game.

Kept free of numpy except inside `rate`, so the website doesn't need it installed.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

# Chosen on the 2024-25 season, then checked on 2025-26 without changes.
PULL_TO_PRIOR = 3.0  # how many games' worth of trust last season's rating gets
CARRY_OVER = 0.85  # how much of last season's rating a team starts with
MARGIN_CAP = 40  # bigger blowouts say nothing more about a team
USUAL_HOME_EDGE = 3.0
MIN_GAMES = 20  # teams with fewer on the schedule aren't in Division I
UNKNOWN_TEAM = -8.0  # starting rating for a team that is new to Division I
LOWER_DIVISION = -25.0

MARKET_WEIGHT = 0.55  # share of a pick that comes from the betting line


@dataclass(frozen=True)
class Game:
    id: str
    date: str  # YYYY-MM-DD, Eastern
    tip: str  # ISO time, UTC
    home_id: str
    away_id: str
    home: str
    away: str
    neutral: bool
    note: str
    home_score: int | None = None
    away_score: int | None = None
    home_conference: str = ""
    away_conference: str = ""
    home_rank: int = 0  # poll rank, or the seed in an NCAA tournament game
    away_rank: int = 0

    @property
    def margin(self) -> int | None:
        if self.home_score is None or self.away_score is None:
            return None
        return self.home_score - self.away_score


@dataclass(frozen=True)
class Ratings:
    """Points better or worse than an average Division I team on a neutral court."""

    teams: dict[str, float]
    home_edge: float

    def margin(self, game: Game) -> float | None:
        """Expected home margin, or None when a team isn't in Division I."""
        if game.home_id not in self.teams or game.away_id not in self.teams:
            return None
        edge = 0.0 if game.neutral else self.home_edge
        return self.teams[game.home_id] - self.teams[game.away_id] + edge


def division_one(schedule: list[Game]) -> list[str]:
    counts = Counter(t for g in schedule for t in (g.home_id, g.away_id))
    return sorted(t for t, n in counts.items() if n >= MIN_GAMES)


def rate(played: list[Game], teams: list[str], prior: dict[str, float]) -> Ratings:
    """Least squares on margins, pulled toward where each team started the season."""
    import numpy as np

    index = {t: i for i, t in enumerate(teams)}
    other = len(teams)  # every lower-division opponent counts as one team
    edge = other + 1
    size = other + 2

    start = np.array([CARRY_OVER * prior.get(t, UNKNOWN_TEAM) for t in teams] + [LOWER_DIVISION])
    a = np.diag(np.r_[np.full(other + 1, PULL_TO_PRIOR), 50.0])
    b = np.r_[PULL_TO_PRIOR * start, 50.0 * USUAL_HOME_EDGE]
    if played:
        rows = np.arange(len(played))
        x = np.zeros((len(played), size))
        x[rows, [index.get(g.home_id, other) for g in played]] += 1
        x[rows, [index.get(g.away_id, other) for g in played]] -= 1
        x[:, edge] = [0.0 if g.neutral else 1.0 for g in played]
        y = np.clip([g.margin for g in played], -MARGIN_CAP, MARGIN_CAP).astype(float)
        a += x.T @ x
        b += x.T @ y
    solved = np.linalg.solve(a, b)
    center = solved[:other].mean() if teams else 0.0
    return Ratings(
        {t: float(solved[i] - center) for t, i in index.items()},
        float(solved[edge]),
    )


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def implied_probability(american: float) -> float:
    if american > 0:
        return 100.0 / (american + 100.0)
    return -american / (100.0 - american)


@dataclass(frozen=True)
class Line:
    """The home team's spread (negative when favored) and the price on each side."""

    spread: float
    home_price: float = -110
    away_price: float = -110
    source: str = ""


@dataclass(frozen=True)
class Pick:
    side: str  # "home" or "away"
    chance: float  # that this side covers

    @property
    def lean(self) -> float:
        return self.chance - 0.5


def pick_against_spread(expected_margin: float, line: Line, sigma: float) -> Pick:
    home_raw = implied_probability(line.home_price)
    away_raw = implied_probability(line.away_price)
    market = home_raw / (home_raw + away_raw)
    model = normal_cdf((expected_margin + line.spread) / sigma)
    home = MARKET_WEIGHT * market + (1 - MARKET_WEIGHT) * model
    return Pick("home", home) if home >= 0.5 else Pick("away", 1 - home)


def grade(side: str, spread: float, margin: float) -> str:
    """How a pick did: win, loss or push."""
    covered = margin + spread
    if covered == 0:
        return "push"
    return "win" if (covered > 0) == (side == "home") else "loss"
