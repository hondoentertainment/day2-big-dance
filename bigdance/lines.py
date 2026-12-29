"""Point spreads: from The Odds API when a key is set, otherwise from ESPN's scoreboard."""

from __future__ import annotations

import os
import re
import statistics
import unicodedata
from typing import Any

import requests

from bigdance.model import Line

ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard"
ODDS_API = "https://api.the-odds-api.com/v4/sports/basketball_ncaab/odds"


def _number(value: Any) -> float | None:
    """ESPN writes lines and prices as numbers, "-8.5", "+110" or "EVEN"."""
    if isinstance(value, str) and value.strip().upper() in ("EVEN", "PK"):
        return 100.0 if value.strip().upper() == "EVEN" else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def from_espn(scoreboard: dict[str, Any]) -> dict[str, Line]:
    """Lines by game id, for games that haven't started."""
    lines: dict[str, Line] = {}
    for event in scoreboard.get("events") or []:
        competition = (event.get("competitions") or [{}])[0]
        state = ((competition.get("status") or event.get("status") or {}).get("type") or {}).get(
            "state"
        )
        odds = next((o for o in competition.get("odds") or [] if o), None)
        if state != "pre" or odds is None:
            continue
        sides = odds.get("pointSpread") or {}
        close = {s: (sides.get(s) or {}).get("close") or {} for s in ("home", "away")}
        spread = _number(close["home"].get("line"))
        if spread is None:
            # The plain number has no reliable sign, so take it from who is favored.
            size = _number(odds.get("spread"))
            home_favored = (odds.get("homeTeamOdds") or {}).get("favorite")
            away_favored = (odds.get("awayTeamOdds") or {}).get("favorite")
            if size is None or (size and not home_favored and not away_favored):
                continue
            spread = -abs(size) if home_favored else abs(size)
        lines[str(event["id"])] = Line(
            spread,
            _number(close["home"].get("odds")) or -110,
            _number(close["away"].get("odds")) or -110,
            (odds.get("provider") or {}).get("name") or "ESPN",
        )
    return lines


def team_key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    # "Iowa St" and "Iowa State" are one school, but "St. John's" is not "State John's".
    plain = re.sub(r"(?<=\w )st\b", "state", plain)
    return re.sub(r"[^a-z0-9]", "", plain)


def from_odds_api(events: list[dict[str, Any]], games: list[dict[str, Any]]) -> dict[str, Line]:
    """The median line across books, matched to our games by team names."""
    ids = {(team_key(g["home"]), team_key(g["away"])): g["id"] for g in games}
    lines: dict[str, Line] = {}
    for event in events:
        home, away = event.get("home_team") or "", event.get("away_team") or ""
        game_id = ids.get((team_key(home), team_key(away)))
        if not game_id:
            continue
        books = []
        for book in event.get("bookmakers") or []:
            for market in book.get("markets") or []:
                sides = {o.get("name"): o for o in market.get("outcomes") or []}
                if market.get("key") == "spreads" and home in sides and away in sides:
                    books.append((sides[home]["point"], sides[home]["price"], sides[away]["price"]))
        if books:
            spread = statistics.median_low([b[0] for b in books])
            at_line = [b for b in books if b[0] == spread]
            lines[game_id] = Line(
                float(spread),
                at_line[0][1],
                at_line[0][2],
                f"median of {len(books)} books" if len(books) > 1 else "1 book",
            )
    return lines


def fetch(day: str, games: list[dict[str, Any]]) -> dict[str, Line]:
    """Lines for one day's games. Raises requests.RequestException when the source is down."""
    key = os.environ.get("ODDS_API_KEY", "").strip()
    if key:
        res = requests.get(
            ODDS_API,
            params={"apiKey": key, "regions": "us", "markets": "spreads", "oddsFormat": "american"},
            timeout=15,
        )
        res.raise_for_status()
        return from_odds_api(res.json(), games)
    res = requests.get(
        ESPN, params={"dates": day.replace("-", ""), "groups": 50, "limit": 400}, timeout=15
    )
    res.raise_for_status()
    return from_espn(res.json())
