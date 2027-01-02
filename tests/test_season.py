from datetime import date, timedelta

from test_model import game

from bigdance import schedule, season

HEADER = (
    "id,game_date,date,neutral_site,status_type_name,status_type_completed,home_id,away_id,"
    "home_display_name,away_display_name,home_score,away_score,notes_headline,"
    "home_conference_id,away_conference_id,home_current_rank,away_current_rank\n"
)


def league(days: int, played: int, start=date(2027, 1, 1)):
    """Teams a > b > c > d play every day; the better team wins by 6 for each step."""
    teams = "abcd"
    out = []
    for n in range(days):
        day = str(start + timedelta(days=n))
        order = [("a", "b"), ("c", "d")] if n % 2 else [("a", "c"), ("d", "b")]
        for home, away in order:
            margin = 6 * (teams.index(away) - teams.index(home))
            out.append(game(home, away, margin if n < played else None, neutral=True, day=day))
    return out


def test_season_is_named_for_the_year_it_ends():
    assert schedule.season_of(date(2026, 11, 3)) == 2027
    assert schedule.season_of(date(2027, 4, 5)) == 2027
    assert schedule.season_of(date(2027, 9, 1)) == 2028


def test_parse_schedule():
    games = schedule.parse(
        (
            HEADER
            + "2,2027-01-05,2027-01-06T00:00Z,TRUE,STATUS_SCHEDULED,FALSE,1,2,Home,Away,0,0,NA,4,7,3.0,NA\n"
            + "1,2027-01-04,2027-01-05T00:00Z,false,STATUS_FINAL,true,1,2,Home,Away,70,65,Cup Final,4,7,3.0,NA\n"
            + "3,2027-01-04,2027-01-05T00:00Z,false,STATUS_CANCELED,false,1,2,Home,Away,NA,NA,NA,4,7,3.0,NA\n"
            + "4,2027-01-04,2027-01-05T00:00Z,false,STATUS_IN_PROGRESS,false,1,2,Home,Away,30,20,NA,4,7,3.0,NA\n"
        ).splitlines()
    )
    assert [g.id for g in games] == ["1", "4", "2"]
    assert (games[0].margin, games[0].neutral, games[0].note) == (5, False, "Cup Final")
    assert (games[0].home_conference, games[0].home_rank, games[0].away_rank) == ("4", 3, 0)
    assert games[1].margin is None  # still being played
    assert (games[2].margin, games[2].neutral, games[2].note) == (None, True, "")


def test_games_are_projected_without_their_own_result():
    games = league(30, played=30)
    before = season.project_as_played(games, {})
    changed = games[:-1] + [game("c", "d", 60, neutral=True, day=games[-1].date)]
    after = season.project_as_played(changed, {})
    assert before[-1].margin == after[-1].margin


def test_build():
    today = date(2027, 1, 25)
    games = league(30, played=24)
    log = [
        {
            "date": "2027-01-24",
            "game_id": games[47].id,
            "side": "home",
            "spread": "-3",
            "chance": "0.53",
            "source": "X",
        },
        {
            "date": "2027-01-24",
            "game_id": games[46].id,
            "side": "away",
            "spread": "-3",
            "chance": "0.52",
            "source": "X",
        },
        {
            "date": "2027-01-25",
            "game_id": games[48].id,
            "side": "home",
            "spread": "-3",
            "chance": "0.52",
            "source": "X",
        },
    ]
    data = season.build(today, 2027, games, league(30, 30, date(2026, 1, 1)), [], log)

    assert [t["team"] for t in data["ratings"]] == ["A", "B", "C", "D"]
    assert data["results_through"] == "2027-01-24"
    assert min(g["date"] for g in data["games"]) == "2027-01-18"

    by_id = {g["id"]: g for g in data["games"]}
    assert by_id[games[47].id]["result"] == "win"
    assert by_id[games[46].id]["result"] == "loss"
    assert "result" not in by_id[games[48].id]
    assert by_id[games[48].id]["pick"] == "home"
    assert data["record"]["picks"] == {
        "since": "2027-01-24",
        "wins": 1,
        "losses": 1,
        "pushes": 0,
        "units": -0.09,
    }


def test_tournament_games_are_found_by_their_note():
    assert season.is_tournament(
        game("a", "b", 1, note="Men's Basketball Championship - South Region - 1st Round")
    )
    assert not season.is_tournament(game("a", "b", 1, note="Big 12 Championship - Final"))


def test_build_before_the_first_game():
    data = season.build(
        date(2027, 1, 1), 2027, league(30, 0), league(30, 30, date(2026, 1, 1)), [], []
    )
    assert data["results_through"] is None
    assert data["record"]["this_season"] == {"games": 0}
    assert data["games"][0]["margin"] > 0
