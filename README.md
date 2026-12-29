# Day 2 Big Dance

A projection for every men's college basketball game, from November through the NCAA
tournament: who should win, by how much, and which side of the betting line to take.

It started as a pick sheet for one day, the second day of the 2026 tournament. It now
follows the whole season and rolls into the next one by itself.

## What's on the site

- **Games** for the past and next seven days, with the projected margin and win chance,
  the final score, and whether the projection was right.
- **Picks against the spread** for games with a betting line, ranked by strength if you like,
  with a button to copy them for a pool.
- **Record** of the projections this season, last season and in the last NCAA tournament,
  and of the picks saved each morning.
- **Ratings** for every Division I team.

## How good is it?

Every game is projected using only results from before that day. The settings were chosen on
2024-25, then run on these seasons without changes:

| Games | Winners picked | Average miss |
| --- | --- | --- |
| All of 2025-26 | 4,131 of 5,752 (72%) | 9.3 points |
| 2026 NCAA tournament | 48 of 67 (72%) | 9.6 points |
| 2026-27 through December 27 | 1,681 of 2,234 (75%) | 10.0 points |

How the picks do against the spread is not known yet: past betting lines weren't available
to test on, so that record starts with the first morning's saved picks. The projections know
nothing about injuries or lineups.

## How it works

1. `bigdance/schedule.py` downloads schedules and results from
   [SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data)
   ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
2. `bigdance/model.py` rates every team from its margins, starting from last season's rating.
   A projection is the gap between two ratings, plus home court unless the site is neutral.
3. `bigdance/lines.py` reads betting lines from ESPN's scoreboard, or from
   [The Odds API](https://the-odds-api.com/) when `ODDS_API_KEY` is set. A pick is 55% the
   line's own prices and 45% the projection.
4. `scripts/update_season.py` puts it together in `data/season.json` and adds the day's picks
   to `data/picks.csv`. The **Update season** GitHub Action runs it every morning from November
   through April and commits the result, which redeploys the site.

If the lines can't be read, the site still shows projections and says that picks are missing.

## Run it

```bash
pip install -r requirements-dev.txt
python run_server.py                # http://localhost:8000
python scripts/update_season.py     # rebuild the season file
pytest && ruff check .
```

Set `ODDS_API_KEY` in the environment to use The Odds API. Docker works too:
`docker build -t day2 . && docker run -p 8000:8000 day2`.

See [DEPLOY.md](DEPLOY.md) for Vercel. For fun and pools, not betting advice.
