from bigdance import bracket
from bigdance.model import Game, Ratings

NOTE = "NCAA Men's Basketball Championship"


def game(n, home, away, margin=None, note="", ranks=(0, 0), conferences=("", ""), neutral=True):
    scores = (None, None) if margin is None else (70 + margin, 70)
    return Game(
        str(n), "2027-03-18", "2027-03-18T20:00Z", home, away, home, away, neutral, note,
        *scores, *conferences, *ranks,
    )  # fmt: skip


def strength(count=140):
    return Ratings({f"t{i}": 20 - i / 4 for i in range(count)}, 3.0)


def official_games(opening=True):
    games, n = [], 0
    for r, region in enumerate(("East", "West", "South", "Midwest")):
        for high in range(1, 9):
            low, n = 17 - high, n + 1
            home, away = f"t{r * 16 + high}", f"t{r * 16 + low}"
            note = f"{NOTE} - {region} Region - 1st Round"
            if high == 1 and opening:
                # Its opponent comes out of an opening-round game.
                games.append(game(n, home, "-2", None, note, (1, 99)))
                n += 1
                note = f"{NOTE} - {region} Region - Opening Round"
                games.append(game(n, away, f"t{100 + r}", 3, note, (16, 16)))
            else:
                games.append(game(n, home, away, None, note, (high, low)))
    return games


def test_reads_the_official_bracket():
    regions = bracket.official(official_games())
    assert set(regions) == {"East", "West", "South", "Midwest"}
    assert regions["East"][1] == {"t1"}
    assert regions["East"][16] == {"t16", "t100"}


def test_bracket_is_not_official_until_it_is_full():
    assert bracket.official(official_games()[:-1]) is None
    assert bracket.official([]) is None


def test_build_official():
    games = official_games()
    names = {f"t{i}": f"Team {i}" for i in range(140)}
    data = bracket.build(2027, games, strength(), 12.0, names)
    assert data["official"] and not data["pairing_known"]
    assert len(data["places"]) == 64 and len(data["teams"]) == 68
    # A 1 seed's first game is against the 16s, and the next place is the 8 seed.
    seeds = [data["teams"][p[0]]["seed"] for p in data["places"][:16]]
    assert tuple(seeds) == bracket.SEED_ORDER
    assert sorted(len(p) for p in data["places"])[-5:] == [1, 2, 2, 2, 2]
    won, lost = data["results"][0]
    assert (data["teams"][won]["name"], data["teams"][lost]["name"]) == ("Team 16", "Team 100")


def conference_season():
    """Twenty conferences of seven, in which the better team always wins."""
    games, n = [], 0
    for c in range(20):
        members = [f"t{c + 20 * k}" for k in range(7)]
        for i, home in enumerate(members):
            for away in members[i + 1 :]:
                n += 1
                games.append(game(n, home, away, 5, "", (0, 0), (str(c + 1), str(c + 1))))
    return games


def test_projected_field():
    games = conference_season()
    regions, automatic = bracket.projected(games, strength(), 12.0)
    everyone = [t for r in regions.values() for teams in r.values() for t in teams]
    assert len(everyone) == len(set(everyone)) == 76
    assert all(set(r) == set(range(1, 17)) for r in regions.values())
    assert automatic == {f"t{i}" for i in range(20)}
    assert {next(iter(r[1])) for r in regions.values()} <= automatic


def test_conference_tournament_winner_takes_the_bid():
    upset = game(999, "t120", "t0", 2, "Some Tournament - Final", (0, 0), ("1", "1"))
    regions, automatic = bracket.projected([*conference_season(), upset], strength(), 12.0)
    assert "t120" in automatic and "t0" not in automatic
    # The favorite still gets in on its results.
    assert any("t0" in teams for r in regions.values() for teams in r.values())


def test_field_size():
    assert bracket.field_size([]) == 76
    assert bracket.field_size([game(i, "a", "b", note=NOTE) for i in range(67)]) == 68
    assert bracket.field_size([game(i, "a", "b", note=NOTE) for i in range(75)]) == 76
