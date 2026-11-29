# Jaipur RERA Dashboard

A self-updating, dependency-free dashboard over **every real-estate project registered with
RERA Rajasthan in Jaipur district** — extracted from the portal's own JSON APIs, never from the
PDFs it hosts.

**Live:** https://mayankmohan1992.github.io/jaipur-rera-dashboard/

| | |
|---|---|
| Projects | 2,416 (Jaipur district, all categories, all statuses) |
| Source | `rera.rajasthan.gov.in` (RERA Rajasthan 2.0 — Angular SPA over a .NET Web API) |
| Data volunteers | project master, Form-A/Form-B payload, unit & plot inventory, cost estimate, document register, QPR/APR, encumbrances, complaint register, agent register |
| Refreshed | daily 06:30 IST by `scripts/refresh.sh` (systemd user timer) — cloud CI cannot reach the portal, see [Automation](#automation) |
| Stack | Python 3 stdlib for ingest · vanilla HTML/CSS/JS for the UI · no build step, no CDN, no database server |

---

## What it answers

Everything the portal holds in tables, sliced any way you like:

- Total projects, by **category** (Group Housing / Plotted / Commercial / Mixed), **status**,
  **tehsil**, **village**, **year of registration** or any **custom date range**.
- **QPR / APR** tab — every project's latest quarterly progress filing: quarter reported, date
  filed, booked / unsold units, % booked, construction progress, and last annual report year,
  sortable by recency or by how many quarters behind. Sold / Unsold also appear as columns on
  Projects and as a filing history in the project modal.
- **Promoter** league tables — project count, declared area, land area, unit count,
  plot count, estimated cost, cases — with drill-through to that promoter's projects.
- **Group & compare** pivot: pick a dimension (promoter, category, year, tehsil, status, promoter
  type, project size band, village) and a metric, get ranked shares and a totals row. This is the
  "group housing by promoter" / "declared area by promoter in FY2026" view.
- **Building configuration** per project: blocks, floors per block, basements, stilts, podiums,
  open and covered parking, sanctioned vs unsanctioned buildings.
- **Unit inventory**: unit counts, BHK/unit-type mix, carpet-area range and per-type counts,
  sold/unsold split, plot count and plot-size range.
- **Cases**: the statewide complaint register, linked to Jaipur **builders** by respondent name
  (the portal's own `ProjectName` field is empty on every row — see
  [`docs/METHOD.md`](docs/METHOD.md) §8).
- **Agents**: all registered real-estate agents in the district.
- **Data quality**: field-by-field coverage, so a blank area is never mistaken for a zero.

Not included by design: the contents of approval letters, sanctioned plans, drawings and other
PDFs. The portal lists them (with links) and this project counts them, but does not parse them.

---

## Quick start

```bash
git clone https://github.com/mayankmohan1992/jaipur-rera-dashboard.git
cd jaipur-rera-dashboard

python3 pipeline/crawl.py       # ~2,400 projects x 2 requests -> raw/*.json.gz
python3 pipeline/fetch_aux.py   # complaints + agents
python3 pipeline/fetch_qpr.py   # quarterly filings -> raw_qpr/ (Sold/Unsold, QPR tab)
python3 pipeline/build.py       # raw/ -> site/data/*.json + site/data/jaipur_rera.db

cd site && python3 -m http.server 8777
open http://localhost:8777
```

No dependencies. Python 3.9+ and a browser. Everything is stdlib: `urllib`, `gzip`, `json`,
`sqlite3`, `concurrent.futures`.

Environment knobs for the crawler: `WORKERS` (default 12; the portal throttles hard above ~16),
`RERA_TIMEOUT` (seconds per request, default 180) and the standard `HTTPS_PROXY` if you need to
route through a proxy. `RERA_API_KEY` overrides the portal's public web key (which ships in its
own JavaScript bundle) without a code change. `crawl.py --limit N` fetches only N uncached
projects, which is the quickest way to smoke-test a change against the live portal.

---

## Repository layout

```
pipeline/
  crawl.py         master list + per-project deep fetch (resumable, threaded)
  fetch_aux.py     statewide complaint register, Jaipur agent register
  fetch_qpr.py     quarterly progress reports (booked / unsold, construction %)
  build.py         normalise -> SQLite + static JSON payloads
  verify.py        the publish gate: row counts, QPR cache, SQLite integrity
  preflight.py     can this machine reach the portal at all?
  place-aliases.json  curated same-village spellings
site/
  index.html       single page
  app.js           filtering, aggregation, charts, detail modal (no framework)
  theme.js         applies a stored dark choice before first paint
  style.css        paper/ink editorial theme, self-hosted type, dense tabular layout
  fonts/           Public Sans (variable) + Spectral, 73 KB total, no CDN
                   light theme by default; the header toggle stores a dark choice in localStorage
  data/            generated: meta, projects, promoters, complaints, agents, timeseries,
                   detail/<id>.json per project, jaipur_rera.db
docs/
  API.md           the reverse-engineered API: endpoints, payloads, auth, quirks
  DATA-DICTIONARY.md  every field, its meaning and its provenance
  METHOD.md        how units and plots are counted, and why that is the hard part
  RUNNER.md        running the refresh on a machine you own
scripts/
  refresh.sh       preflight -> crawl -> aux -> QPR -> build -> verify -> publish
  publish.sh       push site/ to gh-pages (shared by local runs and both workflows)
.github/workflows/
  refresh.yml      reachability probe -> crawl -> build -> publish to gh-pages
  refresh-selfhosted.yml  the same flow on a runner with Indian egress
```

Generated data is deliberately **not** committed: the workflow builds it and deploys it as a
Pages artifact, so the repository stays code-sized and history does not fill with daily snapshots.

---

## How the data is obtained

The site is an Angular SPA; nothing useful is in the HTML. Three endpoints carry the payload:

1. `POST /api/web/Home/GetProjects` with `{"DistrictId":1077, ...}` → all 2,416 Jaipur rows
   (registration no, promoter, category, status, and `EncryptedProjectId`).
2. `GET /HomeWebsite/ProjectDtlsWebsite/<EncryptedProjectId>` → document register, QPR/APR,
   encumbrances, special modifications, and a **second** encrypted id.
3. `GET /HomeWebsite/ViewProjectWebsite?id=<second id>&type=U` → the full Form-A/Form-B object:
   areas, buildings, unit/plot inventory, cost estimate, promoter, banks, milestones.

Plus `GetComplaintDetailsWebsite` (7,903 complaints statewide) and `GetAgents` (10,283 Jaipur
agents). Details, including the API key the web app ships in its own bundle, are in
[`docs/API.md`](docs/API.md).

---

## How units and plots are counted

This is the part that lies quietly, so it is documented rather than assumed
([`docs/METHOD.md`](docs/METHOD.md)):

- The portal repeats a type's **total** count on every unit row (108 studio units → 108 rows each
  saying `count = 108`), and elsewhere groups many plots into one row (`count = 25`). A group's true
  size is therefore `max(rows, stated_count)`; summing the stated column inflates some projects 100×.
- Plotted projects carry the same inventory twice (`PlotDetails` and the allottee list), grouped
  differently. The allottee list wins; `PlotDetails` is only a fallback — otherwise plots double.
- The portal publishes **one** area figure per project, labelled “Total built up area / saleable
  area (in sq. meters)”. It is filled from `BuiltUpAreaFSI` on building projects (2,193 of 2,419)
  and from `SaleableArea` on plotted layouts (265); only 40 projects file both, and when both exist
  they usually carry the same number. The dashboard therefore shows a single **declared area**
  (`area` = built-up, else saleable) and keeps the two raw columns visible in the project record
  and the data-quality tab, where their coverage is 90.66% and 10.95% respectively.
- `TotalBuildingCount` on a plotted project is the plot count, not a building count, so
  "buildings" comes from the building rows when they exist.

---

## The dashboard

- All filtering is client-side over one 2.5 MB JSON file — instant, no server, works offline.
- Deep detail is lazy: `data/detail/<id>.json` is fetched only when a project is opened.
- Units toggle between m² and ft²; the portal is native m².
- Export CSV exports exactly the current selection, not the whole dataset.
- `site/data/jaipur_rera.db` is a SQLite mirror for anyone who wants to run their own SQL. Every
  core field is a typed column (`INTEGER`/`REAL`/`TEXT`) — never inferred from the first row — and
  the table carries indexes on `cat`, `status`, `tehsil`, `regYear`, `promoterKey` and `regDate`,
  with `unitMix` kept as a JSON column and a small `meta` table holding the as-of stamp:

```sql
SELECT promoter, COUNT(*) n, SUM(saleable) sqm, SUM(totalCost) cost
FROM projects WHERE cat='Group Housing' AND regYear='2026'
GROUP BY promoter ORDER BY sqm DESC LIMIT 20;

-- unit mix straight out of SQLite's JSON functions
SELECT name, json_extract(unitMix, '$."2BHK"') AS two_bhk
FROM projects WHERE json_extract(unitMix, '$."2BHK"') > 0
ORDER BY two_bhk DESC LIMIT 10;
```

---

## Automation

The portal **cannot be crawled from GitHub-hosted runners.** They run in Azure, and
`reraapi.rajasthan.gov.in` drops their traffic at the packet level: DNS resolves to
`103.203.139.246`, the TCP handshake never completes, and every retry ends in
`[Errno 110] Connection timed out`. Measured 19 Nov 2026 from an `eastus` runner —
`tcp/443` and `tcp/80` both blackholed, while consumer-ISP probes from the US, Germany,
Poland and Russia connected in ~3 s. Five scheduled runs, five identical failures on
the first request. That is a network policy, not a code fault, so no amount of retrying
or timeout tuning fixes it.

The pipeline therefore runs where Indian egress exists, and publishing is a plain branch push.

**Local / scheduled refresh** — `scripts/refresh.sh`:

1. `preflight.py` — proves this machine can actually reach the portal before spending 35 minutes.
2. `crawl.py` — full re-crawl (every project's detail is re-fetched, so revisions, status
   changes and new registrations all land).
3. `fetch_aux.py` — complaint + agent registers.
4. `build.py` — normalises into `site/data/`.
5. `verify.py` — refuses to publish a short dataset (row-count vs master, promoter floor,
   registration dates present, detail-file coverage, SQLite integrity and row count).
6. `scripts/publish.sh` — force-pushes `site/` to the `gh-pages` branch, which is what Pages
   serves, stamping the CSS/JS URLs so a deploy is never masked by the Pages edge cache.

Daily at 06:30 IST via a systemd user timer:

```bash
systemctl --user list-timers jaipur-rera-refresh.timer
systemctl --user status jaipur-rera-refresh.service
journalctl --user -u jaipur-rera-refresh.service -n 50
```

`Persistent=true` means a missed run fires on the next boot, so a laptop that was asleep
at 06:30 still refreshes. Manual run:

```bash
./scripts/refresh.sh              # full crawl + publish
./scripts/refresh.sh --no-crawl   # rebuild from the raw/ cache and publish
./scripts/refresh.sh --no-push    # build only, preview with `cd site && python3 -m http.server`
```

**GitHub Actions** (`.github/workflows/refresh.yml`) still runs on schedule and on push, but
first calls `preflight.py`. When the runner cannot reach the portal it skips the crawl and
exits **green** with a summary explaining why — a red X for someone else's firewall teaches
nothing and hides real failures. `.github/workflows/refresh-selfhosted.yml` is the variant that
does the full crawl, on a runner you own with the `rera` label; it is dispatch-only until such
a runner exists, because a scheduled job no runner can claim sits `queued` for ever (see
`docs/RUNNER.md`). The two workflows hold separate `concurrency` groups — sharing one meant the
unclaimable job's queue slot cancelled this workflow's daily run every morning.

**Heads-up on freshness:** while the portal stays unreachable from GitHub's Azure egress, the
scheduled workflow can only *report*, not refresh. The data on the site is as old as the last
run of `scripts/refresh.sh` or of the self-hosted job; the page says so in a red notice once
`meta.json` is more than three days old.

---

## Security notes

- The page is static and ships a strict `Content-Security-Policy`: `script-src 'self'`, no inline
  scripts and no inline event handlers. It can only fetch its own `data/` payloads.
- Every value read from the portal is escaped before it reaches `innerHTML`; the CSV export uses
  RFC 4180 quoting rather than HTML escaping, so exported fields are not mangled.
- The repository holds no secrets. The RERA key is the portal's own public web key (it ships in
  the portal's JavaScript bundle) and is overridable with `RERA_API_KEY`. CI passes
  `GITHUB_TOKEN` through a step environment rather than writing it into a runner-wide git config,
  and every Action is pinned to a commit SHA.
- Generated data (`raw/`, `raw_qpr/`, `site/data/`) and old scratch exports stay untracked.

## Caveats

- Unofficial. RERA Rajasthan is the authority; this is a convenience layer over its public data.
- **Cases are builder-level, not project-level.** The complaint register has a `ProjectName`
  column that is empty on all 7,903 rows, so a case can only be attached to its respondent. A
  project's case count is its promoter's case count in Jaipur — the UI labels the column
  *Builder cases* and shows the promoter's portfolio size next to it.
- Areas are as filed by promoters. A promoter's own numbers are not audited by RERA at filing time.
- Registration dates come from the certificate string (`RAJ/P/2026/5551 (12/11/2026)`), which is
  the most reliable date field the API exposes.

## Licence

MIT for the code. The data belongs to RERA Rajasthan.
