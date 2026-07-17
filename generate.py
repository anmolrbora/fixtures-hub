#!/usr/bin/env python3
"""Fetch upcoming fixtures for every team in teams.json from ESPN's public
schedule API and write one normalized data/<slug>.json per team.

Output is deterministic (sorted events, sorted keys, no run timestamps), so
a file only changes when the fixtures themselves change — the CI commit step
relies on this.

Failure policy: if any competition fetch fails for a team, the existing
data file is kept untouched (stale-but-complete beats fresh-but-missing a
competition). A fresh team with no existing file gets whatever succeeded.
"""

import json
import os
import sys
import time
import urllib.request
from urllib.error import URLError

API = (
    "https://site.api.espn.com/apis/site/v2/sports/soccer/"
    "{league}/teams/{team}/schedule?fixture=true"
)

DATA_DIR = "data"
SLEEP_BETWEEN_REQUESTS = 0.15


def fetch_events(league_code, team_id):
    url = API.format(league=league_code, team=team_id)
    req = urllib.request.Request(url, headers={"User-Agent": "fixtures-hub"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp).get("events", [])


def iso_date(espn_date):
    # ESPN dates look like 2026-08-23T15:30Z (minutes precision, UTC)
    d = espn_date.rstrip("Z")
    if len(d) == 16:  # missing seconds
        d += ":00"
    return d + "Z"


def normalize_event(event, comp_code, comp_name):
    comp = event["competitions"][0]
    competitors = comp.get("competitors", [])
    home = next((c for c in competitors if c.get("homeAway") == "home"), None)
    away = next((c for c in competitors if c.get("homeAway") == "away"), None)
    if not home or not away:
        return None
    venue = comp.get("venue", {})
    return {
        "id": event["id"],
        "date": iso_date(event["date"]),
        "time_valid": event.get("timeValid", True),
        "competition": comp_code,
        "competition_name": comp_name,
        "home": home["team"]["shortDisplayName"],
        "away": away["team"]["shortDisplayName"],
        "venue": venue.get("fullName", ""),
        "city": venue.get("address", {}).get("city", ""),
    }


def generate_team(team, comp_names):
    events = {}
    failed = False
    for code in team["competitions"]:
        try:
            for ev in fetch_events(code, team["id"]):
                norm = normalize_event(ev, code, comp_names.get(code, code))
                if norm:
                    events.setdefault(norm["id"], norm)
        except (URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            failed = True
            print(f"warning: {team['slug']}/{code}: {exc}", file=sys.stderr)
        time.sleep(SLEEP_BETWEEN_REQUESTS)

    path = os.path.join(DATA_DIR, f"{team['slug']}.json")
    if failed and os.path.exists(path):
        print(f"keeping existing {path} (fetch incomplete)", file=sys.stderr)
        return "kept"

    fixtures = sorted(events.values(), key=lambda e: (e["date"], e["id"]))
    payload = {"team": team["slug"], "fixtures": fixtures}
    content = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return "unchanged"
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return "updated"


def main():
    with open("teams.json", encoding="utf-8") as f:
        registry = json.load(f)
    os.makedirs(DATA_DIR, exist_ok=True)

    counts = {"updated": 0, "unchanged": 0, "kept": 0}
    for team in registry["teams"]:
        result = generate_team(team, registry["competition_names"])
        counts[result] += 1
        if result == "updated":
            print(f"updated {team['slug']}")

    print(f"done: {counts}")
    if counts["kept"] == len(registry["teams"]):
        print("error: every team fetch failed", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
