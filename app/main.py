"""The website: one page, and the JSON behind it.

Projections come from data/season.json, rebuilt every morning. Betting lines are read
live for games that haven't started.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from bigdance import lines
from bigdance.model import Line, pick_against_spread

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

DATA: dict[str, Any] = json.loads((ROOT / "data" / "season.json").read_text(encoding="utf-8"))
BRACKET: dict[str, Any] | None = json.loads(
    (ROOT / "data" / "bracket.json").read_text(encoding="utf-8")
)
DATES = sorted({g["date"] for g in DATA["games"]})

ESPN_CACHE_SECONDS = 600
ODDS_API_CACHE_SECONDS = 3600  # every read uses up the key's monthly allowance
RETRY_SECONDS = 60

_cache: dict[str, tuple[float, dict[str, Line] | None]] = {}
_lock = threading.Lock()


def _live_lines(day: str) -> dict[str, Line] | None:
    """Lines by game id, or None when the source can't be read."""
    paid = bool(os.environ.get("ODDS_API_KEY", "").strip())
    key = "all" if paid else day  # The Odds API returns every upcoming day at once
    with _lock:
        expires, found = _cache.get(key, (0.0, None))
        if time.monotonic() < expires:
            return found
        try:
            found = lines.fetch(day, DATA["games"])
            keep = ODDS_API_CACHE_SECONDS if paid else ESPN_CACHE_SECONDS
        except (requests.RequestException, ValueError):
            found, keep = None, RETRY_SECONDS
        _cache[key] = (time.monotonic() + keep, found)
        return found


def _started(game: dict[str, Any]) -> bool:
    return datetime.fromisoformat(game["tip"]) <= datetime.now(UTC)


def _with_pick(game: dict[str, Any], line: Line) -> dict[str, Any]:
    pick = pick_against_spread(game["margin"], line, DATA["sigma"])
    return game | {
        "spread": line.spread,
        "pick": pick.side,
        "cover_chance": round(pick.chance, 3),
        "line_source": line.source,
    }


app = FastAPI(title="Day 2 Big Dance", version="1.0.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "day2-bigdance"}


@app.get("/api/season")
def season() -> JSONResponse:
    keys = ("season", "built_on", "results_through", "sigma", "home_edge", "ratings", "record")
    return JSONResponse(
        {k: DATA[k] for k in keys} | {"dates": DATES},
        headers={"Cache-Control": "public, max-age=0, s-maxage=600"},
    )


@app.get("/api/bracket")
def bracket() -> JSONResponse:
    if not BRACKET:
        raise HTTPException(404, "There is no bracket yet.")
    return JSONResponse(
        BRACKET,
        headers={"Cache-Control": "public, max-age=0, s-maxage=600"},
    )


@app.get("/api/games/{day}")
def games(day: str) -> JSONResponse:
    if day not in DATES:
        raise HTTPException(404, "No games on that date.")
    listed = [g for g in DATA["games"] if g["date"] == day]
    # Picks saved in the morning stay as they were: those are the ones that get graded.
    need = {
        g["id"] for g in listed if "pick" not in g and g["home_score"] is None and not _started(g)
    }
    found = _live_lines(day) if need else {}
    out = [
        _with_pick(g, found[g["id"]]) if found and g["id"] in need and g["id"] in found else g
        for g in listed
    ]
    return JSONResponse(
        {"date": day, "games": out, "lines_available": found is not None},
        headers={"Cache-Control": f"public, max-age=0, s-maxage={60 if found is None else 300}"},
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/bracket")
def bracket_page() -> FileResponse:
    return FileResponse(WEB / "bracket.html")


# On Vercel these come from public/, which the build copies from web/.
app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")
