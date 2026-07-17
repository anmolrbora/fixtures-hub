#!/usr/bin/env python3
"""One-off: build teams.json from ESPN's per-league teams endpoints.

Re-run at the start of a season to pick up promoted/relegated clubs.
Preserves nothing from the previous file — the registry is fully
derived from the current league memberships.
"""

import json
import re
import time
import unicodedata
import urllib.request

TEAMS_API = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams"

UEFA = ["uefa.champions", "uefa.europa", "uefa.europa.conf", "uefa.super_cup"]

LEAGUES = [
    {
        "code": "eng.1",
        "name": "Premier League",
        "slug": "premier-league",
        "country": "England",
        "competitions": ["eng.1", "eng.fa", "eng.league_cup", "eng.charity"] + UEFA,
    },
    {
        "code": "esp.1",
        "name": "La Liga",
        "slug": "la-liga",
        "country": "Spain",
        "competitions": ["esp.1", "esp.copa_del_rey", "esp.super_cup"] + UEFA,
    },
    {
        "code": "ita.1",
        "name": "Serie A",
        "slug": "serie-a",
        "country": "Italy",
        "competitions": ["ita.1", "ita.coppa_italia", "ita.super_cup"] + UEFA,
    },
    {
        "code": "ger.1",
        "name": "Bundesliga",
        "slug": "bundesliga",
        "country": "Germany",
        "competitions": ["ger.1", "ger.dfb_pokal", "ger.super_cup"] + UEFA,
    },
    {
        "code": "fra.1",
        "name": "Ligue 1",
        "slug": "ligue-1",
        "country": "France",
        "competitions": ["fra.1", "fra.coupe_de_france", "fra.super_cup"] + UEFA,
    },
]

COMPETITION_NAMES = {
    "eng.1": "Premier League",
    "eng.fa": "FA Cup",
    "eng.league_cup": "Carabao Cup",
    "eng.charity": "Community Shield",
    "esp.1": "La Liga",
    "esp.copa_del_rey": "Copa del Rey",
    "esp.super_cup": "Supercopa de España",
    "ita.1": "Serie A",
    "ita.coppa_italia": "Coppa Italia",
    "ita.super_cup": "Supercoppa Italiana",
    "ger.1": "Bundesliga",
    "ger.dfb_pokal": "DFB-Pokal",
    "ger.super_cup": "DFL-Supercup",
    "fra.1": "Ligue 1",
    "fra.coupe_de_france": "Coupe de France",
    "fra.super_cup": "Trophée des Champions",
    "uefa.champions": "Champions League",
    "uefa.europa": "Europa League",
    "uefa.europa.conf": "Conference League",
    "uefa.super_cup": "UEFA Super Cup",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "fixtures-hub"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def slugify(name, team_id):
    # ESPN's own slugs drop accented characters entirely ("1_fc_kln"),
    # so build ours from the display name with transliteration instead.
    ascii_name = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    )
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug or f"team-{team_id}"


def main():
    teams = []
    seen_slugs = {}
    for league in LEAGUES:
        data = fetch(TEAMS_API.format(league=league["code"]))
        entries = data["sports"][0]["leagues"][0]["teams"]
        for entry in entries:
            t = entry["team"]
            slug = slugify(t["displayName"], t["id"])
            if slug in seen_slugs:
                slug = f"{slug}-{league['country'].lower()}"
            seen_slugs[slug] = True
            teams.append(
                {
                    "id": t["id"],
                    "slug": slug,
                    "name": t["displayName"],
                    "short_name": t.get("shortDisplayName", t["displayName"]),
                    "league": league["code"],
                    "competitions": league["competitions"],
                }
            )
        print(f"{league['name']}: {len(entries)} teams")
        time.sleep(0.3)

    registry = {
        "leagues": [
            {
                "code": lg["code"],
                "name": lg["name"],
                "slug": lg["slug"],
                "country": lg["country"],
            }
            for lg in LEAGUES
        ],
        "competition_names": COMPETITION_NAMES,
        "teams": sorted(teams, key=lambda t: t["slug"]),
    }
    with open("teams.json", "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    print(f"wrote teams.json with {len(teams)} teams")


if __name__ == "__main__":
    main()
