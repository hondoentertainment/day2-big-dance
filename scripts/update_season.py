"""Daily update: results, ratings, projections, and today's picks saved before tip-off.

Usage: python scripts/update_season.py
Writes data/season.json and data/bracket.json, and appends to data/picks.csv.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bigdance import lines, schedule, season
from bigdance.model import pick_against_spread

SEASON = ROOT / "data" / "season.json"
BRACKET = ROOT / "data" / "bracket.json"
PICKS = ROOT / "data" / "picks.csv"
FIELDS = ["date", "game_id", "side", "spread", "chance", "source"]


def read_log(year: int) -> list[dict[str, str]]:
    """This season's saved picks. Earlier seasons stay in the file but aren't counted."""
    if not PICKS.exists():
        return []
    with PICKS.open(newline="", encoding="utf-8") as f:
        return [
            r
            for r in csv.DictReader(f)
            if schedule.season_of(datetime.fromisoformat(r["date"])) == year
        ]


def new_picks(data: dict, today: str, saved: set[str], now: datetime) -> list[dict[str, str]]:
    upcoming = [
        g
        for g in data["games"]
        if g["date"] == today
        and g["id"] not in saved
        and g["home_score"] is None
        and datetime.fromisoformat(g["tip"]) > now
    ]
    if not upcoming:
        return []
    found = lines.fetch(today, upcoming)
    rows = []
    for g in upcoming:
        if line := found.get(g["id"]):
            pick = pick_against_spread(g["margin"], line, data["sigma"])
            rows.append(
                {
                    "date": today,
                    "game_id": g["id"],
                    "side": pick.side,
                    "spread": f"{line.spread:g}",
                    "chance": f"{pick.chance:.3f}",
                    "source": line.source,
                }
            )
    return rows


def main() -> int:
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    year = schedule.season_of(today)
    try:
        games = schedule.fetch(year)
    except requests.HTTPError as err:
        if err.response.status_code != 404:
            raise
        # The new season's schedule isn't out yet, so stay on the finished one.
        year -= 1
        games = schedule.fetch(year)
    past = schedule.fetch(year - 1), schedule.fetch(year - 2)
    log = read_log(year)
    data = season.build(today, year, games, *past, log)

    try:
        added = new_picks(data, str(today), {r["game_id"] for r in log}, now)
    except requests.RequestException as err:
        # Projections don't need the lines, so publish them anyway.
        print(f"No picks saved, the lines couldn't be read: {type(err).__name__}", file=sys.stderr)
        added = []
    if added:
        is_new = not PICKS.exists()
        with PICKS.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerows(added)
        data = season.build(today, year, games, *past, log + added)

    for path, content in ((BRACKET, data.pop("bracket")), (SEASON, data)):
        path.write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"{year}: results through {data['results_through']}, {len(data['ratings'])} teams, "
        f"{len(data['games'])} games shown, {len(added)} picks saved"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
