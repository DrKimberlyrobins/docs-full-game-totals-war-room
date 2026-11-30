"""Save same-book, pregame market snapshots for today's Central Time slate."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

BOOKS = "draftkings,fanduel,caesars"
CENTRAL = ZoneInfo("America/Chicago")
PATH = Path("line-history.json")


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def capture():
    now = datetime.now(timezone.utc)
    local = now.astimezone(CENTRAL)
    day = local.date().isoformat()
    hour = local.strftime("%Y-%m-%d %H")
    history = json.loads(PATH.read_text()) if PATH.exists() else {"attempted": [], "snapshots": []}
    key = os.environ.get("ODDS_API_KEY")
    if not key or not 10 <= local.hour < 18 or hour in history["attempted"]:
        return

    history["attempted"] = [h for h in history["attempted"] if h.startswith(day)] + [hour]
    query = urlencode({"apiKey": key, "bookmakers": BOOKS,
                       "markets": "spreads,totals", "oddsFormat": "american"})
    url = "https://api.the-odds-api.com/v4/sports/basketball_ncaab/odds/?" + query
    try:
        with urlopen(url, timeout=20) as response:
            events = json.load(response)
    except (URLError, TimeoutError, ValueError):
        print("::warning::Odds feed unavailable. Existing snapshots retained.")
        PATH.write_text(json.dumps(history, separators=(",", ":")))
        return

    timestamp = datetime.now(timezone.utc)
    games = []
    for event in events:
        tip = parse_time(event["commence_time"])
        if tip <= timestamp or tip.astimezone(CENTRAL).date().isoformat() != day:
            continue
        books = {}
        for book in event["bookmakers"]:
            markets = {}
            for market in book["markets"]:
                updated = market.get("last_update") or book.get("last_update")
                if not updated or parse_time(updated) >= tip:
                    continue
                outcomes = {o["name"]: [o["point"], o["price"]] for o in market["outcomes"]}
                if outcomes:
                    markets[market["key"]] = {"updated": updated, "outcomes": outcomes}
            if markets:
                books[book["key"]] = markets
        if books:
            games.append({"id": event["id"], "home": event["home_team"],
                          "away": event["away_team"], "tip": event["commence_time"], "books": books})
    cutoff = timestamp - timedelta(days=30)
    history["snapshots"] = [s for s in history["snapshots"] if parse_time(s["time"]) >= cutoff]
    history["snapshots"].append({"time": timestamp.isoformat(), "day": day, "games": games})
    PATH.write_text(json.dumps(history, separators=(",", ":")))


if __name__ == "__main__":
    capture()
