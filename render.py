#!/usr/bin/env python3
"""Render the static site into site/ from teams.json + data/*.json.

Everything under site/ is disposable build output: HTML pages, ICS feeds,
sitemap, robots.txt and copied static assets. Set SITE_URL when the real
domain is live; it feeds canonicals, the sitemap and subscribe links.
"""

import datetime
import json
import os
import re
import shutil
import sys
from urllib.parse import urlsplit

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

import icsgen

SITE_URL = os.environ.get("SITE_URL", "https://fixtures-hub.pages.dev").rstrip("/")
SITE_NAME = os.environ.get("SITE_NAME", "Fixtures Hub")
SITE_HOST = urlsplit(SITE_URL).netloc
OUT = "site"

env = Environment(
    loader=FileSystemLoader("templates"),
    autoescape=select_autoescape(["html"]),
)


def date_human(iso_date):
    dt = datetime.datetime.strptime(iso_date, "%Y-%m-%dT%H:%M:%SZ")
    return dt.strftime("%a %d %b %Y, %H:%M")


def load_fixtures(slug, now_iso):
    path = os.path.join("data", f"{slug}.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        fixtures = json.load(f)["fixtures"]
    # keep matches until ~3h after kickoff so "today's game" doesn't vanish at KO
    cutoff = (
        datetime.datetime.strptime(now_iso, "%Y-%m-%dT%H:%M:%SZ")
        - datetime.timedelta(hours=3)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for fx in fixtures:
        if fx["date"] < cutoff:
            continue
        fx = dict(fx, date_human=date_human(fx["date"]))
        out.append(fx)
    return out


def parse_front_matter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.DOTALL)
    meta = {}
    body = text
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        body = m.group(2)
    return meta, body


def write_page(path, template, **ctx):
    os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
    html = env.get_template(template).render(
        site_url=SITE_URL, site_name=SITE_NAME, site_host=SITE_HOST, **ctx
    )
    with open(os.path.join(OUT, path), "w", encoding="utf-8") as f:
        f.write(html)


def team_jsonld(team, fixtures):
    events = []
    for fx in fixtures[:5]:
        ev = {
            "@type": "SportsEvent",
            "name": f"{fx['home']} vs {fx['away']}",
            "startDate": fx["date"],
            "sport": "Soccer",
            "homeTeam": {"@type": "SportsTeam", "name": fx["home"]},
            "awayTeam": {"@type": "SportsTeam", "name": fx["away"]},
        }
        if fx["venue"]:
            ev["location"] = {"@type": "Place", "name": fx["venue"]}
        events.append(ev)
    if not events:
        return None
    blob = json.dumps(
        {"@context": "https://schema.org", "@graph": events}, ensure_ascii=False
    )
    # rendered with |safe inside <script>, so a "</" in any name must not
    # be able to close the tag
    return blob.replace("</", "<\\/")


def main():
    with open("teams.json", encoding="utf-8") as f:
        registry = json.load(f)
    leagues = registry["leagues"]
    teams = registry["teams"]
    teams_by_league = {}
    for t in teams:
        teams_by_league.setdefault(t["league"], []).append(t)
    for members in teams_by_league.values():
        members.sort(key=lambda t: t["name"])
    league_by_code = {lg["code"]: lg for lg in leagues}

    now_iso = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "feeds"))
    for name in os.listdir("static"):
        shutil.copy(os.path.join("static", name), os.path.join(OUT, name))

    sitemap_paths = ["/"]
    all_team_fixtures = {}

    # --- team pages + feeds ---
    for team in teams:
        fixtures = load_fixtures(team["slug"], now_iso)
        all_team_fixtures[team["slug"]] = fixtures
        league = league_by_code[team["league"]]
        next_match = fixtures[0] if fixtures else None
        desc = f"Free auto-updating {team['name']} fixtures calendar."
        if next_match:
            desc += (
                f" Next match: {next_match['home']} vs {next_match['away']}"
                f" on {next_match['date_human']}."
            )
        desc += " Subscribe once in Apple, Google or Outlook Calendar."
        write_page(
            f"teams/{team['slug']}/index.html",
            "team.html",
            page_title=f"{team['name']} Fixtures Calendar — Sync to Apple, Google & Outlook",
            meta_description=desc,
            canonical_path=f"/teams/{team['slug']}/",
            leagues=leagues,
            league=league,
            league_teams=teams_by_league[team["league"]],
            team=team,
            fixtures=fixtures,
            next_match=next_match,
            jsonld=team_jsonld(team, fixtures),
        )
        ics = icsgen.build_calendar(team["name"], fixtures, SITE_HOST)
        with open(
            os.path.join(OUT, "feeds", f"{team['slug']}.ics"),
            "w",
            encoding="utf-8",
            newline="",
        ) as f:
            f.write(ics)
        sitemap_paths.append(f"/teams/{team['slug']}/")

    # --- league pages ---
    week_ahead = (
        datetime.datetime.strptime(now_iso, "%Y-%m-%dT%H:%M:%SZ")
        + datetime.timedelta(days=7)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    for league in leagues:
        members = teams_by_league[league["code"]]
        seen = {}
        for t in members:
            for fx in all_team_fixtures[t["slug"]]:
                if fx["date"] <= week_ahead:
                    seen.setdefault(fx["id"], fx)
        upcoming = sorted(seen.values(), key=lambda fx: (fx["date"], fx["id"]))
        write_page(
            f"leagues/{league['slug']}/index.html",
            "league.html",
            page_title=f"{league['name']} Fixtures Calendars — Every Club, Auto-Updating",
            meta_description=(
                f"Subscribable fixture calendars for all {len(members)} "
                f"{league['name']} clubs. One-click add to Apple, Google or "
                "Outlook Calendar; kick-off changes sync automatically."
            ),
            canonical_path=f"/leagues/{league['slug']}/",
            leagues=leagues,
            league=league,
            league_teams=members,
            upcoming=upcoming,
        )
        sitemap_paths.append(f"/leagues/{league['slug']}/")

    # --- homepage ---
    write_page(
        "index.html",
        "index.html",
        page_title=f"{SITE_NAME} — Football Fixtures in Your Calendar, Auto-Updated",
        meta_description=(
            "Free subscribable fixture calendars for every club in the Premier "
            "League, La Liga, Serie A, Bundesliga and Ligue 1. Add your team to "
            "Apple, Google or Outlook Calendar in one tap."
        ),
        canonical_path="/",
        leagues=leagues,
        teams_by_league=teams_by_league,
        team_count=len(teams),
    )

    # --- guides ---
    guides = []
    for name in sorted(os.listdir("content/guides")):
        meta, body = parse_front_matter(os.path.join("content/guides", name))
        guides.append(meta)
        write_page(
            f"guides/{meta['slug']}/index.html",
            "page.html",
            page_title=f"{meta['title']} — {SITE_NAME}",
            meta_description=meta["description"],
            canonical_path=f"/guides/{meta['slug']}/",
            leagues=leagues,
            body=markdown.markdown(body),
        )
        sitemap_paths.append(f"/guides/{meta['slug']}/")
    write_page(
        "guides/index.html",
        "guides_index.html",
        page_title=f"Calendar Subscription Guides — {SITE_NAME}",
        meta_description=(
            "How to subscribe to auto-updating fixture calendars on iPhone, "
            "Android, Google Calendar and Outlook."
        ),
        canonical_path="/guides/",
        leagues=leagues,
        guides=guides,
    )
    sitemap_paths.append("/guides/")

    # --- boilerplate pages ---
    for name in sorted(os.listdir("content/pages")):
        meta, body = parse_front_matter(os.path.join("content/pages", name))
        write_page(
            f"{meta['slug']}/index.html",
            "page.html",
            page_title=f"{meta['title']} — {SITE_NAME}",
            meta_description=meta["description"],
            canonical_path=f"/{meta['slug']}/",
            leagues=leagues,
            body=markdown.markdown(body),
        )
        sitemap_paths.append(f"/{meta['slug']}/")

    # --- sitemap + robots ---
    urls = "\n".join(
        f"  <url><loc>{SITE_URL}{p}</loc></url>" for p in sitemap_paths
    )
    with open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}\n</urlset>\n"
        )
    with open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")

    print(f"rendered {len(sitemap_paths)} pages + {len(teams)} feeds -> {OUT}/")


if __name__ == "__main__":
    main()
