"""The NCAA tournament bracket: the real one once it is set, a projected one until then."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from bigdance.model import Game, Ratings, normal_cdf

TOURNAMENT = "Men's Basketball Championship"
REGION = re.compile(r"Championship - (\w+) Region")

# The order the seeds are drawn in, so that neighbours meet.
SEED_ORDER = (1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15)
SLOTS = 64

# Which regions meet in the Final Four, by season. The NCAA announces it with the bracket and
# the schedule doesn't say, so add it on Selection Sunday. Until then the best No. 1 seed's
# region is put opposite the fourth best's.
FINAL_FOUR: dict[int, tuple[tuple[str, str], tuple[str, str]]] = {
    2024: (("East", "West"), ("Midwest", "South")),
    2025: (("South", "West"), ("East", "Midwest")),
    2026: (("West", "Midwest"), ("South", "East")),
}


def is_tournament(game: Game) -> bool:
    return TOURNAMENT in game.note


def field_size(games: list[Game]) -> int:
    """68 teams through 2026 and 76 since: one more than the number of games."""
    listed = sum(is_tournament(g) for g in games)
    return listed + 1 if listed >= 67 else 76


def official(games: list[Game]) -> dict[str, dict[int, set[str]]] | None:
    """Teams by region and seed, or None until every place is filled.

    A place holds two teams when they play each other in the opening round for it.
    """
    regions: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    for g in games:
        region = REGION.search(g.note)
        if not is_tournament(g) or not region:
            continue
        for team, seed in ((g.home_id, g.home_rank), (g.away_id, g.away_rank)):
            if 1 <= seed <= 16 and not team.startswith("-"):
                regions[region[1]][seed].add(team)
    whole = len(regions) == 4 and all(
        set(r) == set(range(1, 17)) and all(len(teams) <= 2 for teams in r.values())
        for r in regions.values()
    )
    return {name: dict(seeds) for name, seeds in regions.items()} if whole else None


def conference_of(games: list[Game], teams: set[str]) -> dict[str, str]:
    seen: dict[str, Counter[str]] = defaultdict(Counter)
    for g in games:
        for team, conference in ((g.home_id, g.home_conference), (g.away_id, g.away_conference)):
            if team in teams and conference.isdigit():
                seen[team][conference] += 1
    return {team: counts.most_common(1)[0][0] for team, counts in seen.items()}


def resumes(games: list[Game], ratings: Ratings, sigma: float) -> dict[str, float]:
    """Wins above what a team on the edge of the field would have against the same schedule."""
    ranked = sorted(ratings.teams.values(), reverse=True)
    edge_team = ranked[min(44, len(ranked) - 1)]
    out: dict[str, float] = defaultdict(float)
    for g in games:
        if g.margin is None or is_tournament(g):
            continue
        court = 0.0 if g.neutral else ratings.home_edge
        for team, other, home, won in (
            (g.home_id, g.away_id, court, g.margin > 0),
            (g.away_id, g.home_id, -court, g.margin < 0),
        ):
            # Lower-division opponents count for nothing, as they do for the committee.
            if team in ratings.teams and other in ratings.teams:
                expected = normal_cdf((edge_team - ratings.teams[other] + home) / sigma)
                out[team] += won - expected
    return out


def committee_order(games: list[Game], ratings: Ratings, sigma: float) -> dict[str, float]:
    """A score for each team, higher being better, that orders them roughly as the committee does.

    Mostly the results, with a little of how good the team is. On Selection Sunday this named
    64, 67 and 67 of the 68 teams in 2024, 2025 and 2026.
    """
    resume = resumes(games, ratings, sigma)
    return {t: r / 5 + resume.get(t, 0.0) for t, r in ratings.teams.items()}


def automatic_bids(
    games: list[Game], conferences: dict[str, str], score: dict[str, float]
) -> dict[str, str]:
    """Each conference's champion: the one that won its tournament, or else its best team."""
    bids: dict[str, str] = {}
    for team in sorted(score, key=score.__getitem__, reverse=True):
        if team in conferences:
            bids.setdefault(conferences[team], team)
    for g in games:
        ours = conferences.get(g.home_id)
        final = g.note.endswith("- Final") and g.margin is not None
        if final and ours and ours == conferences.get(g.away_id):
            bids[ours] = g.home_id if g.margin > 0 else g.away_id
    return bids


def projected(
    games: list[Game], ratings: Ratings, sigma: float
) -> tuple[dict[str, dict[int, set[str]]], set[str]]:
    """Our guess at the field, and which of its teams are in as conference champions."""
    size = field_size(games)
    score = committee_order(games, ratings, sigma)
    conferences = conference_of(games, set(ratings.teams))
    automatic = set(automatic_bids(games, conferences, score).values())
    rest = [t for t in sorted(score, key=score.__getitem__, reverse=True) if t not in automatic]
    at_large = rest[: size - len(automatic)]

    # Half of the opening round is the weakest champions, half the weakest at-large teams.
    pairs = size - SLOTS
    places: list[tuple[float, set[str]]] = []
    for group in (sorted(automatic, key=score.__getitem__, reverse=True), at_large):
        direct, playing = group[:-pairs], group[-pairs:]
        places += [(score[t], {t}) for t in direct]
        for i in range(0, pairs, 2):
            places.append((score[playing[i]], set(playing[i : i + 2])))
    places.sort(key=lambda p: -p[0])

    names = ("East", "West", "South", "Midwest")
    regions: dict[str, dict[int, set[str]]] = {n: {} for n in names}
    for i, (_, teams) in enumerate(places):
        line, spot = divmod(i, 4)
        regions[names[spot if line % 2 == 0 else 3 - spot]][line + 1] = teams
    return regions, automatic


def build(
    season: int, games: list[Game], ratings: Ratings, sigma: float, names: dict[str, str]
) -> dict[str, Any]:
    """What the bracket page needs: 64 places in drawing order, and the results so far."""
    regions = official(games)
    is_official = regions is not None
    automatic: set[str] = set()
    if regions is None:
        regions, automatic = projected(games, ratings, sigma)

    def best(region: str) -> float:
        return max(ratings.teams.get(t, -99.0) for t in regions[region][1])

    if is_official and season in FINAL_FOUR:
        halves = FINAL_FOUR[season]
        pairing_known = True
    else:
        first, second, third, fourth = sorted(regions, key=best, reverse=True)
        halves = ((first, fourth), (second, third))
        pairing_known = False
    order = [r for half in halves for r in half]

    entrants = [
        (region, seed, team)
        for region in order
        for seed in SEED_ORDER
        for team in sorted(regions[region][seed], key=lambda t: -ratings.teams.get(t, -99.0))
    ]
    index = {team: i for i, (_, _, team) in enumerate(entrants)}
    places = [
        [index[t] for t in sorted(regions[r][s], key=index.__getitem__)]
        for r in order
        for s in SEED_ORDER
    ]
    beaten = [
        [index[g.home_id], index[g.away_id]]
        if (g.margin or 0) > 0
        else [index[g.away_id], index[g.home_id]]
        for g in games
        if is_official
        and is_tournament(g)
        and g.margin is not None
        and g.home_id in index
        and g.away_id in index
    ]
    return {
        "official": is_official,
        "pairing_known": pairing_known,
        "regions": order,
        "sigma": sigma,
        "teams": [
            {
                "name": names[t],
                "seed": seed,
                "rating": round(ratings.teams.get(t, -20.0), 2),
                **({"champion": True} if t in automatic else {}),
            }
            for _, seed, t in entrants
        ],
        "places": places,
        "results": beaten,
    }
