"""Season schedules and results from SportsDataverse (CC BY 4.0), rebuilt every morning."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from datetime import date

import requests

from bigdance.model import Game

URL = (
    "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
    "espn_mens_college_basketball_schedules/mbb_schedule_{season}.csv"
)


def season_of(day: date) -> int:
    """A season is named for the year it ends. The next one starts to matter in September."""
    return day.year + (day.month >= 9)


def _score(row: dict[str, str], side: str) -> int | None:
    try:
        return int(float(row[f"{side}_score"]))
    except ValueError:
        return None


def _whole(value: str) -> int:
    try:
        return int(float(value))
    except ValueError:
        return 0


def parse(lines: Iterable[str]) -> list[Game]:
    games: dict[str, Game] = {}
    for row in csv.DictReader(lines):
        if row["status_type_name"] in ("STATUS_CANCELED", "STATUS_POSTPONED", "STATUS_FORFEIT"):
            continue
        # The feed's scores for unfinished games are 0-0 or partial.
        done = row["status_type_completed"].lower() == "true"
        home_score, away_score = (
            (_score(row, "home"), _score(row, "away")) if done else (None, None)
        )
        if done and home_score == away_score:
            continue
        note = row["notes_headline"]
        games[row["id"]] = Game(
            id=row["id"],
            date=row["game_date"],
            tip=row["date"],
            home_id=row["home_id"],
            away_id=row["away_id"],
            home=row["home_display_name"],
            away=row["away_display_name"],
            neutral=row["neutral_site"].lower() == "true",
            note="" if note in ("NA", "nan") else note,
            home_score=home_score,
            away_score=away_score,
            home_conference=row["home_conference_id"],
            away_conference=row["away_conference_id"],
            home_rank=_whole(row["home_current_rank"]),
            away_rank=_whole(row["away_current_rank"]),
        )
    return sorted(games.values(), key=lambda g: (g.date, g.tip, g.id))


def fetch(season: int) -> list[Game]:
    res = requests.get(URL.format(season=season), timeout=120)
    res.raise_for_status()
    csv.field_size_limit(10**9)
    return parse(io.StringIO(res.content.decode("utf-8")))
