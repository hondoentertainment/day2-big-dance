"""The website, run on the season file that ships with it. No network."""

from datetime import UTC, datetime, timedelta

import pytest
import requests
from fastapi.testclient import TestClient

from app import main
from bigdance.model import Line

client = TestClient(main.app)
SOON = (datetime.now(UTC) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%MZ")
BASE = {
    "date": "2027-01-05",
    "home": "Home",
    "away": "Away",
    "neutral": False,
    "note": "",
    "margin": 9.0,
    "home_chance": 0.77,
    "home_score": None,
    "away_score": None,
}


@pytest.fixture
def day(monkeypatch):
    games = [
        BASE | {"id": "new", "tip": SOON},
        BASE
        | {
            "id": "saved",
            "tip": SOON,
            "spread": -2.0,
            "pick": "home",
            "cover_chance": 0.6,
            "line_source": "X",
        },
        BASE | {"id": "started", "tip": "2020-01-01T00:00Z"},
    ]
    monkeypatch.setitem(main.DATA, "games", games)
    monkeypatch.setattr(main, "DATES", ["2027-01-05"])
    monkeypatch.setattr(main, "_cache", {})
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    calls = []

    def answer(result):
        def fetch(day, games):
            calls.append(day)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(main.lines, "fetch", fetch)
        return calls

    return answer


def get():
    body = client.get("/api/games/2027-01-05").json()
    return body, {g["id"]: g for g in body["games"]}


def test_live_lines_become_picks_and_saved_picks_stay(day):
    line = Line(-4.0, source="Live")
    calls = day({"new": line, "saved": line, "started": line})
    body, games = get()
    assert body["lines_available"]
    assert (games["new"]["pick"], games["new"]["spread"]) == ("home", -4.0)
    assert games["saved"]["spread"] == -2.0
    assert "pick" not in games["started"]
    get()
    assert len(calls) == 1  # cached


def test_projections_survive_a_missing_line_source(day):
    calls = day(requests.ConnectionError())
    body, games = get()
    assert not body["lines_available"]
    assert games["new"]["margin"] == 9.0
    get()
    assert len(calls) == 1  # doesn't hammer a source that is down


def test_unknown_day():
    assert client.get("/api/games/1999-01-01").status_code == 404
    assert client.get("/api/games/nonsense").status_code == 404


def test_shipped_season_is_whole():
    body = client.get("/api/season").json()
    assert len(body["ratings"]) > 340
    assert body["record"]["last_season"]["games"] > 4000
    ids = [g["id"] for g in main.DATA["games"]]
    assert len(ids) == len(set(ids))
    assert all(0 <= g["home_chance"] <= 1 for g in main.DATA["games"])


def test_page_and_assets():
    assert "Day 2 Big Dance" in client.get("/").text
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/api/health").json()["status"] == "ok"


def test_bracket_page_and_data():
    assert "Win your bracket pool" in client.get("/bracket").text
    body = client.get("/api/bracket").json()
    assert len(body["places"]) == 64
    assert sorted(t for p in body["places"] for t in p) == list(range(len(body["teams"])))


def test_no_bracket_yet(monkeypatch):
    monkeypatch.setattr(main, "BRACKET", None)
    assert client.get("/api/bracket").status_code == 404
