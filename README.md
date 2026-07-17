# fixtures-hub

Programmatic static site: subscribable, auto-updating football fixture
calendars for every club in Europe's top five leagues. One page + one
`.ics` feed per team, rebuilt every 6 hours by GitHub Actions and served
from Cloudflare Pages.

Grown out of [football-fixtures-calendar-sync](https://github.com/anmolrbora/football-fixtures-calendar-sync).

## How it fits together

```
teams.json          team/league registry (regenerate each season, see below)
generate.py         ESPN API -> data/<slug>.json   (committed; deterministic)
render.py           data/ + content/ + templates/ -> site/   (build output)
icsgen.py           fixture JSON -> RFC 5545 .ics
content/            markdown guides + about/contact/privacy
.github/workflows/  6h cron: generate -> commit data -> render -> deploy
```

## Local build

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python generate.py     # ~3 min, ~600 polite API calls
.venv/bin/python render.py       # -> site/
cd site && python3 -m http.server 8000
```

## Deploy setup (one-time)

1. Create a Cloudflare Pages project named `fixtures-hub` (Direct Upload).
2. Repo settings → Secrets: `CLOUDFLARE_API_TOKEN` (Pages:Edit), `CLOUDFLARE_ACCOUNT_ID`.
3. Repo settings → Variables: `SITE_URL` (e.g. `https://yourdomain.com`), `SITE_NAME`.
4. Point the custom domain at the Pages project in the Cloudflare dashboard.

## Season rollover

Promoted/relegated clubs change league membership each season:

```sh
.venv/bin/python scripts/bootstrap_teams.py   # rewrites teams.json
```

Old teams' data files can be deleted or left; only teams in `teams.json`
are rendered.

## AdSense (deferred until the site is indexed)

Ad slots are marked in the templates as `<!-- ad-slot:... -->` comments.
After approval: replace them with AdSense units, add the Google CMP
consent snippet to `base.html`, and drop an `ads.txt` into `static/`.
