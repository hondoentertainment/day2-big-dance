import pytest

from bigdance.lines import from_espn, from_odds_api, team_key


def event(odds, state="pre"):
    return {"id": "1", "competitions": [{"status": {"type": {"state": state}}, "odds": odds}]}


def espn(odds, state="pre"):
    return from_espn({"events": [event(odds, state)]}).get("1")


def test_espn_point_spread_with_prices():
    line = espn(
        [
            {
                "provider": {"name": "DraftKings"},
                "spread": -8.5,
                "pointSpread": {
                    "home": {"close": {"line": "-8.5", "odds": "-115"}},
                    "away": {"close": {"line": "+8.5", "odds": "EVEN"}},
                },
            }
        ]
    )
    assert (line.spread, line.home_price, line.away_price, line.source) == (
        -8.5,
        -115,
        100,
        "DraftKings",
    )


@pytest.mark.parametrize("size", [4.5, -4.5])
@pytest.mark.parametrize(("home_favored", "spread"), [(True, -4.5), (False, 4.5)])
def test_espn_sign_comes_from_the_favorite(size, home_favored, spread):
    line = espn(
        [
            {
                "spread": size,
                "homeTeamOdds": {"favorite": home_favored},
                "awayTeamOdds": {"favorite": not home_favored},
            }
        ]
    )
    assert line.spread == spread
    assert line.home_price == line.away_price == -110


@pytest.mark.parametrize("odds", [None, [], [None], [{}], [{"spread": 3.5}], [{"spread": None}]])
def test_espn_without_a_usable_line(odds):
    assert espn(odds) is None


def test_espn_ignores_started_games():
    assert espn([{"spread": 0}], "in") is None


def test_odds_api_uses_the_median_book():
    def book(spread, home_price):
        return {
            "markets": [
                {
                    "key": "spreads",
                    "outcomes": [
                        {"name": "Iowa St Cyclones", "point": spread, "price": home_price},
                        {"name": "Miami Hurricanes", "point": -spread, "price": -105},
                    ],
                }
            ]
        }

    events = [
        {
            "home_team": "Iowa St Cyclones",
            "away_team": "Miami Hurricanes",
            "bookmakers": [book(-6, -112), book(-6.5, -110), book(-7, -108)],
        },
        {"home_team": "Someone", "away_team": "Else", "bookmakers": []},
    ]
    games = [{"id": "9", "home": "Iowa State Cyclones", "away": "Miami Hurricanes"}]
    lines = from_odds_api(events, games)
    assert list(lines) == ["9"]
    assert (lines["9"].spread, lines["9"].home_price, lines["9"].source) == (
        -6.5,
        -110,
        "median of 3 books",
    )


def test_team_names():
    assert team_key("Iowa St Cyclones") == team_key("Iowa State Cyclones")
    assert team_key("St. John's Red Storm") == team_key("St John's Red Storm")
    assert team_key("San José State Spartans") == team_key("San Jose St Spartans")
    assert team_key("Miami Hurricanes") != team_key("Miami (OH) RedHawks")
