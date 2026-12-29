import random

import pytest

from bigdance.model import Game, Line, Ratings, division_one, grade, pick_against_spread, rate


def game(
    home: str,
    away: str,
    margin: int | None = None,
    *,
    neutral=False,
    day="2027-01-05",
    n=0,
    note="",
):
    scores = (None, None) if margin is None else (70 + margin, 70)
    return Game(
        f"{day}-{home}-{away}-{n}",
        day,
        f"{day}T23:00Z",
        home,
        away,
        home.upper(),
        away.upper(),
        neutral,
        note,
        *scores,
    )


def test_home_court_counts_only_at_home():
    ratings = Ratings({"a": 5.0, "b": 2.0}, home_edge=3.0)
    assert ratings.margin(game("a", "b")) == 6.0
    assert ratings.margin(game("b", "a")) == 0.0
    assert ratings.margin(game("a", "b", neutral=True)) == 3.0


def test_no_projection_against_a_lower_division_team():
    assert Ratings({"a": 5.0}, 3.0).margin(game("a", "tiny")) is None


def test_ratings_recover_true_strength():
    rng = random.Random(1)
    truth = {f"t{i}": float(i - 10) for i in range(21)}
    played = []
    for n in range(1200):
        home, away = rng.sample(sorted(truth), 2)
        neutral = n % 3 == 0
        margin = truth[home] - truth[away] + (0 if neutral else 4) + rng.gauss(0, 5)
        played.append(game(home, away, round(margin) or 1, neutral=neutral, n=n))
    ratings = rate(played, sorted(truth), {})
    assert ratings.home_edge == pytest.approx(4, abs=0.7)
    for team, strength in truth.items():
        assert ratings.teams[team] == pytest.approx(strength, abs=1.5)


def test_season_starts_from_last_seasons_ratings():
    ratings = rate([], ["good", "bad"], {"good": 20.0, "bad": -20.0})
    assert ratings.teams["good"] == pytest.approx(17)
    assert ratings.teams["bad"] == pytest.approx(-17)


def test_teams_with_few_games_are_not_division_one():
    schedule = [game("a", "b", n=n) for n in range(20)] + [game("a", "tiny")]
    assert division_one(schedule) == ["a", "b"]


def test_picks_the_side_the_projection_likes():
    line = Line(spread=-3.5)
    home = pick_against_spread(10.0, line, 12.0)
    away = pick_against_spread(0.0, line, 12.0)
    assert (home.side, away.side) == ("home", "away")
    # The chance always belongs to the side picked.
    assert home.chance > 0.5 and away.chance > 0.5


def test_prices_move_the_pick():
    even = pick_against_spread(3.5, Line(-3.5), 12.0)
    assert even.chance == pytest.approx(0.5)
    assert (
        pick_against_spread(3.5, Line(-3.5, home_price=-130, away_price=110), 12.0).side == "home"
    )
    assert (
        pick_against_spread(3.5, Line(-3.5, home_price=110, away_price=-130), 12.0).side == "away"
    )


@pytest.mark.parametrize(
    ("side", "spread", "margin", "result"),
    [
        ("home", -3.5, 4, "win"),
        ("home", -3.5, 3, "loss"),
        ("away", -3.5, 3, "win"),
        ("away", 7, -7, "push"),
        ("home", 7, -6, "win"),
        ("away", 7, -8, "win"),
    ],
)
def test_grade(side, spread, margin, result):
    assert grade(side, spread, margin) == result
