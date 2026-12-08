# Job Radar

A personal job-hunting backend. It reads job postings **straight from employers' own career pages
and public applicant-tracking-system (ATS) boards**, stores them in PostgreSQL, tracks when each
posting appears and disappears, scores every job against *your* profile, and exposes everything
through a documented REST API. A React web app (in `../frontend`) uses that API,
and the same app works from your phone on your home network.

Built for one person on one laptop, Kenya first: Kenyan jobs are listed before everything else,
and nothing runs in the background unless you ask for it.

- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [Using it from your phone](#using-it-from-your-phone-same-wi-fi)
- [Everyday commands](#everyday-commands)
- [Configuration](#configuration)
- [Employers and sources](#employers-and-sources)
- [How freshness works](#how-freshness-works)
- [Working your hunt](#working-your-hunt)
- [Notifications, e-mail and system health](#notifications-e-mail-and-system-health)
- [API overview](#api-overview)
- [Data management](#data-management)
- [Tests and quality](#tests-and-quality)
- [Architecture and project layout](#architecture-and-project-layout)
- [Logging](#logging)
- [Deploying](#deploying-for-free)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)

---

## What it does

| Area | What you get |
|---|---|
| **Collecting** | 12 source adapters (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday, Taleo, Oracle Recruiting Cloud, SuccessFactors, Cornerstone, BambooHR, WordPress job feeds) plus a configurable CSS-selector scraper that also reads PDF adverts and detail pages. |
| **Freshness** | Every posting is tracked as open or closed. A failed fetch closes nothing, a suspiciously small response never closes a whole board, and old postings with no closing date are dropped. |
| **Kenya first** | `is_kenya` on every job; Kenyan jobs sort first; Nairobi gets its own tier; the rest stay visible as secondary. |
| **Your hunt** | Each job gets a fit score with reasons, a role group, the skills it asks for (yours vs the gap), experience level, CV match, and a verified-open status. |
| **Tracking** | Saved / applied / interview / offer / rejected stages with notes, contacts, interviews, a checklist, follow-up days, a calendar file and a weekly review. |
| **Staying informed** | A digest of what changed, an in-app notification bell, optional e-mail and system pop-ups, alerts when a source breaks, and a system-health page. |
| **Insight** | Trends per week, time-to-close per employer, skills in demand, saved searches, CSV export, posting history with diffs. |

## Quick start

Prerequisites: [Docker](https://docs.docker.com/get-docker/) and [`uv`](https://docs.astral.sh/uv/).
Python 3.13 is installed by `uv`.

**Everything in containers** (database + API + web app) is described in the
[top-level README](../README.md). This file is the backend reference. The API alone:

```bash
docker compose -f ../docker-compose.yml up --build db api
# API http://localhost:8000   Swagger http://localhost:8000/docs   ReDoc http://localhost:8000/redoc
```

**Local development** (hot-reloading API, Postgres in Docker):

```bash
cp .env.example .env     # then edit what you need (see Configuration)
uv sync                  # creates .venv with Python 3.13
make up                  # postgres only
make migrate             # alembic upgrade head
make seed                # example employers (idempotent)
make run                 # API with --reload on http://127.0.0.1:8000
```

**The web app** lives in `../frontend` (TanStack Start + React):

```bash
cd ../frontend
npm install
npm run dev              # http://localhost:3000
```

Open `http://localhost:3000`, press **Scan now** in the sidebar, and the jobs appear.

> After a reboot the database container may be stopped. Run `make up` before `make run` if the
> API logs "connection refused" on port 5432.

## Using it from your phone (same Wi-Fi)

The laptop runs the API and the web app; the phone only needs a browser.

1. **Start the API so it listens on the network:** `make run-lan` (instead of `make run`).
   It binds to `0.0.0.0` and accepts browser origins from private addresses
   (`10.x`, `192.168.x`, `172.16–31.x`, `*.local`) via `JOBRADAR_CORS_ALLOW_LAN=true`.
2. **Start the web app as usual:** `npm run dev` in `../frontend`. It listens on every interface
   on port 3000.
3. **Find the laptop's address:** `hostname -I` and take the one that looks like `192.168.x.x` or
   `10.x.x.x`.
4. **Open it on the phone:** `http://<that address>:3000`. The app calls the API on the *same
   address*, port 8000, so there is nothing to configure (a fixed `localhost` would mean the
   phone itself). Use "Add to Home screen" to make it feel like an app.
5. **Firewall:** if the page does not load, allow ports 3000 and 8000 from your network, e.g.
   `sudo ufw allow from 192.168.0.0/16 to any port 3000,8000 proto tcp`
   (use `10.0.0.0/8` for `10.x` networks).

Good to know:

- The laptop must be on and both devices on the same network. The address can change when you
  reconnect; run `hostname -I` again.
- There is no HTTPS on a home network. Use this only on a network you trust: anyone on it can
  open the app. Set `JOBRADAR_API_KEY` to require a key for changes, and enter it on the phone
  under **Settings → Connection**.
- To point the web app somewhere else, set `VITE_API_BASE_URL` in `../frontend/.env.development`
  or change the address under **Settings → Connection** (saved per browser).

## Everyday commands

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop the `db` PostgreSQL container from `../docker-compose.yml`; it also restarts by itself after a reboot (`restart: unless-stopped`) |
| `make backup` | Dump `job_radar` to `~/db-backups/job_radar-<timestamp>.dump` (restore command in the Makefile). Run it yourself; there is no scheduler |
| `make migrate` | Apply database migrations |
| `make seed` | Insert the example employers (safe to re-run) |
| `make demo` / `make demo-clear` | Add / remove made-up sample data (fictional employers, jobs, scans and tracker) so you can explore every page |
| `make run` | API on `127.0.0.1:8000` with auto-reload |
| `make run-lan` | API on `0.0.0.0:8000`, reachable from your phone |
| `make scan` / `make scan EMPLOYER=slug` | Run one scan now (all employers / one) |
| `make test` · `make lint` · `make typecheck` · `make format` | Quality checks |
| `make docs` | Regenerate `docs/openapi.json` and `docs/API_ENDPOINTS.md` |

CLI (`uv run python -m job_radar.cli <command>`):

| Command | What it does |
|---|---|
| `ingest [--employer slug]` | Run a scan (same as `make scan`) |
| `purge --before YYYY-MM-DD --confirm` | Delete closed jobs closed before a date |
| `reclassify` | Re-derive `is_kenya` after editing region rules or employer countries |
| `enrich` | Re-fill salary / employment type from descriptions after changing the rules |

## Configuration

Settings are `JOBRADAR_*` environment variables, read from the process environment and a local
`.env` file (git-ignored). Every one is documented in [`.env.example`](.env.example). Several can
also be changed at runtime from **Settings** in the app, and a saved value wins over the
environment default.

| Setting | Purpose |
|---|---|
| `JOBRADAR_DATABASE_URL` | SQLAlchemy URL, e.g. `postgresql+psycopg://user:pass@localhost:5432/jobradar` |
| `JOBRADAR_API_KEY` | If set, write / admin / ingestion endpoints require `X-API-Key` |
| `JOBRADAR_CORS_ORIGINS` | Comma-separated allowed browser origins |
| `JOBRADAR_CORS_ALLOW_LAN` | Also accept private-network origins (set by `make run-lan`) |
| `JOBRADAR_APP_URL` | Where the web app runs; links in e-mails point here (default `http://localhost:3000`) |
| `JOBRADAR_SCAN_STALE_AFTER_HOURS` | The UI warns when the last scan is older (default 24) |
| `JOBRADAR_CATCH_UP_ON_START` | Run one scan at API start when the last one is stale |
| `JOBRADAR_MAX_UNDATED_AGE_DAYS` | Drop postings with no closing date older than this (default 60, 0 = keep) |
| `JOBRADAR_ROLE_KEYWORDS` | Words that mark a job as "your role" and list it first |
| `JOBRADAR_HUNT_PROFILE_PATH` | Your own hunt profile TOML (default: the packaged one; editable in the UI) |
| `JOBRADAR_NOTIFY_MIN_SCORE` | Alert for new jobs scoring at least this (0 = off) |
| `JOBRADAR_NOTIFY_DESKTOP` / `JOBRADAR_NOTIFY_EMAIL` | System pop-ups (default off) / e-mail alerts |
| `JOBRADAR_SMTP_HOST` `_PORT` `_USERNAME` `_PASSWORD` `_FROM` | Mail server for alerts |
| `JOBRADAR_NOTIFY_EMAIL_TO` | Default alert address (editable in Settings) |
| `JOBRADAR_SOURCE_ALERT_AFTER_RUNS` | Alert after a source fails this many scans in a row (default 2) |
| `JOBRADAR_SCRAPE_*` | Concurrency, timeout, retries, per-host delay, User-Agent |
| `JOBRADAR_LOG_FORMAT` | `json` (default) or `console` for local development |

### E-mail alerts (Gmail example)

1. In your Google account turn on 2-step verification and create an **App password**.
2. Put it in `.env` (never in a tracked file):

   ```
   JOBRADAR_SMTP_HOST=smtp.gmail.com
   JOBRADAR_SMTP_PORT=587
   JOBRADAR_SMTP_USERNAME=you@gmail.com
   JOBRADAR_SMTP_PASSWORD=<app password>
   JOBRADAR_SMTP_FROM=you@gmail.com
   JOBRADAR_NOTIFY_EMAIL=true
   ```
3. Restart the API, then in **Settings → Scans & alerts → Notifications** set the address that
   should receive alerts, tick **E-mail**, and press **Send a test notification**.

Mails are sent as multipart (plain text + a styled HTML card per job). Sending retries once after
a timeout. The **System health** page shows whether the mail login works (it logs in but never
sends a message).

## Employers and sources

Each employer has an `ats_type` that picks the adapter, an `ats_identifier`, and an optional
`selector_config` (JSON options). Manage them in the app (**Employers**) or via
`/api/v1/employers`.

| `ats_type` | `ats_identifier` | Notes / `selector_config` |
|---|---|---|
| `greenhouse` | board token | |
| `lever` | company slug | |
| `ashby` | job-board name | |
| `workable` | account subdomain | |
| `smartrecruiters` | company id | `country`, `region`, `city`, `q`, `job_url_template` |
| `workday` | `host/tenant/site` | `search_text` (e.g. `"Kenya"`) pre-filters; pages through every posting |
| `taleo` | `host/careerSection` | Reads the list's Closing Date column when the board labels it so |
| `oracle_cloud` | `host/siteNumber` | Oracle Recruiting Cloud (e.g. KCB, Safaricom) |
| `successfactors` | career-site host | Reads the public sitemap; `cities` keeps Kenyan postings |
| `cornerstone` | `host/careerSiteId` | `country_codes` (e.g. `["KE"]`) |
| `postbank` | portal host (`recruitment.postbank.co.ke`) | Reads the portal's public JSON: full text and the closing date |
| `snapstar` | company slug (`vcb` for `snapstartalent.com/vcb/vacancies`) | Reads the portal's sitemap and each job page's structured data: full text, posted and closing dates |
| `peopleshr` | portal host (`apollogrouprec.peopleshr.com`) | Reads the hSenid Biz / PeoplesHR portal's public vacancy JSON, each advert page and its attached PDF advert (full text); the closing day is the one the advert page shows. Applying needs a login on the portal |
| `wp_rest` | WordPress REST collection URL (`https://www.craftsilicon.com/wp-json/wp/v2/job_opportunity`) | Reads a custom post type from the site's public REST API; `selector_config.keep_locations` keeps only matching locations (Craft Silicon: Nairobi); one copy of each opening when the site has several languages |; `selector_config.max_undated_age_days` gives it its own undated-age limit (see below)
| `bamboohr` | subdomain | |
| `wordpress` | RSS feed URL | `max_age_days`, `visible_listing_url` (+ `vacancy_path_prefix`, `description_selector` when the feed is stale), `job_manager_ajax` |
| `generic_html` | — | CSS selectors (below) |

**Any employer** can set `default_location` in `selector_config` (e.g. `"Nairobi, Kenya"`): jobs
whose page states no place get it. **Ingestion → Employer health** shows a plain-words fix for each
failing or empty source, and **Test** (`POST /api/v1/ingestion/employers/{id}/test`) fetches one
source right now and shows what came back, storing nothing.

**`generic_html` options** (all selectors are CSS, relative to each item except `item_selector`):
`item_selector`, `title_selector`, `url_selector`, `location_selector`, `department_selector`,
`employment_type_selector`, `posted_selector`, `expiry_selector`; a selector of `.` means the
item's own text. Extras: `pdf_detail` (read linked PDF adverts with `pypdf`), `detail_pdf_selector`
(on each job's own page, the element whose `src`/`href` is the advert PDF), `detail_selector`
(open each job's own page for the description, same host, robots-respecting),
`id_selector` + `url_template` (rows with only postback links), and `empty_markers`
("watch mode": track a page that currently lists nothing, and fail loudly when its "no
vacancies" message disappears so you know selectors are needed).

**Adding an employer:** `POST /api/v1/employers/discover {"url": "<careers page>"}` detects the
ATS from URLs on the page, verifies the identifier against the live source and returns a
ready-to-save suggestion (identifiers are only ever read from URLs, never guessed). The
Employers page has a **Detect** button for it.

**Seeding:** `make seed` inserts many example Kenyan and international employers. Rows whose
page has no readable board yet are inactive placeholders with the reason in their name. The
seed never wakes up employers you deleted (`--include-international` opts in).

**Etiquette:** descriptive User-Agent, per-host delay, robots.txt respected, no attempt to evade
bot protection, and no use of paid APIs or job aggregators. Sites that block automated clients are
left inactive.

## How freshness works

- After a **successful** fetch of an employer every returned job is upserted
  (`last_seen_at = now`), jobs not returned are closed, closed jobs that reappear are reopened,
  and edits are detected via `content_hash` (the previous version is kept for the history view).
- A **failed** fetch closes nothing.
- **Mass-close guard:** when a fetch returns under half of an employer's open jobs, missing jobs
  are only closed after being absent for 7 days, and the run shows a warning.
- **Old undated postings:** no closing date plus a posted date older than
  `max_undated_age_days` means the posting is not stored and is hidden everywhere. Postings with
  a closing date, or without a posted date, are never affected. The limit is global (Settings,
  default 60 days); an employer can have its own with `"max_undated_age_days": 120` in its
  `selector_config` (`0` = no limit, only sensible for a source that lists open postings only).
- **Expired postings** (past their deadline) are never listed or counted.
- **No scheduler by default** (built for a laptop that is not always on): use **Scan now**,
  `make scan`, the optional catch-up scan at start, or a cron job / GitHub Actions
  ([`.github/workflows/ingest.yml`](.github/workflows/ingest.yml)).

## Working your hunt

- **Profile:** `modules/hunt/profile.toml` defines the role groups (13 by default, plus a keyword fallback group), technologies (priority /
  other / business), exclusions and verification windows. Edit your copy in **Settings → My
  hunt**; saved edits override the packaged file and can be restored.
- **Fit score** (0–100) with `reasons`: role group from the title, priority technologies, Nairobi /
  Kenya tier, work arrangement, permanent employment. Contract, remote-only, frontend-focused
  and outside-Kenya jobs go to a *filtered-out* group with the reason stated.
- **Verified open:** a job is "confirmed" when it is on the employer's page, recently seen and
  not past a deadline; otherwise "unverified" with the reason.
- **Skills gap:** `skills` lists what a posting names: yours first, then other required, then
  nice-to-have (a sentence-level "added advantage" heuristic).
- **Experience level:** `experience_years` and `seniority` are read only from explicit statements.
- **City:** a posting that says only "Kenya" still gets the Nairobi tier when its text states the
  city; bare mentions and several cities are ignored.
- **CV match:** save your CV text (a default CV ships and can be edited or reset). Each job gets
  a 0–100 skill overlap and the skills missing from your CV. It stays local.
- **Decisions and learning:** saved / applied / interview / offer / rejected / ruled out.
  Similar-looking titles to ruled-out jobs rank lower, to liked ones higher (explained in
  `reasons`). Saving a filtered-out job overrides the rule and says which rule it was.
- **Mute:** hide employers or title words; they move to the filtered-out group.
- **Tracker:** notes, follow-up day, contacts, interviews, a preparation checklist, stage
  history, a weekly review, `GET /hunt/calendar.ics` for your calendar app, and your applications
  as a PDF (`GET /hunt/applications.pdf`: #, employer, job, location, date applied, closing day,
  status, follow-up and note; landscape A4, header repeated on every page) that
  `POST /hunt/applications/email` sends as an attachment through your SMTP settings.
- **Duplicates:** postings with the same employer, title and location fold into the newest.

## Notifications, e-mail and system health

- **Bell:** every alert is recorded in the app (`GET /notifications`) with an unread count.
- **After a scan** (UI, API, `make scan`): new jobs scoring at least `notify_min_score`, inside
  your criteria and undecided, are announced; a source failing (or going empty after having
  jobs) `source_alert_after_runs` scans in a row alerts once and stays quiet until it recovers.
- **Optional channels:** e-mail (see above) and a system pop-up (`notify-send`, off by default).
- **On demand:** `POST /notifications/best-matches` sends the current top matches whether or not
  they are new (button: *Send me my current best matches*); `POST /notifications/test` checks
  the setup.
- **System health:** `GET /system/health` and the **System health** page check the API, database,
  migrations, scan freshness, employer sources, the SMTP login, pop-ups and disk space.

## Local AI (optional)

Off by default. When on, an [Ollama](https://ollama.com) server on your own machine reads adverts,
compares them with your CV and answers questions in the chat. Nothing leaves the laptop, and
scans, scoring and the dashboard never wait for it or fail because of it.

```bash
ollama pull gemma3:4b          # reads adverts and chats (~3 GB)
ollama pull embeddinggemma     # compares requirements with your CV lines
```

Then Settings > AI > turn on. The split of work: **the model only reads and compares; plain code
decides** whether you meet a requirement, from "My facts" (Settings > AI): your degree, jobs with
dates and the technologies you confirmed for each. Experience in "3 years of Java" is counted only
from jobs you tagged Java on, with overlapping jobs merged. A failed mandatory requirement is shown,
never used to hide a job. CV evidence is labelled direct / transferable / missing from embedding
similarity; it is a guide, not proof.

- A job is analysed on demand (button in the job preview) and, after a scan, for up to
  `JOBRADAR_AI_AUTO_MAX_JOBS` new role-related jobs. Unchanged jobs are never re-read: results are
  keyed by the job's content hash, the model names and the CV hash, so changing the advert, the CV
  or a model marks them stale.
- On a CPU laptop one advert takes roughly 1-3 minutes, which is why it runs in the background.
- `python -m job_radar.cli ai-benchmark --employer postbank-kenya --model gemma3:4b --model qwen3:4b`
  prints what each model finds and how long it takes; the printed similarities are what the cut-offs
  `JOBRADAR_AI_DIRECT_SIMILARITY` (0.55) and `JOBRADAR_AI_TRANSFERABLE_SIMILARITY` (0.40) were set from.
- Settings: `JOBRADAR_AI_ENABLED`, `JOBRADAR_OLLAMA_URL`, `JOBRADAR_AI_MODEL`,
  `JOBRADAR_AI_EMBED_MODEL` (all overridable from the UI).
- The chat (`POST /ai/chat`) first has the model **plan** the question (`modules/ai/queries.py`):
  it picks from fixed choices (your tracker or the open jobs, which stages, employer, a period,
  which fields to show, sort, count/group) and writes no free text and no dates. Code checks the
  plan against your own words and data (an employer is found in your employer list, a period needs
  a time word, a sort needs a cue word, a lookup must be about your jobs), fills what the small
  model left out, and runs the query, so every id, name and date in the answer comes from the
  database. "What did I ask?" is answered by quoting the messages. Anything else (fit with your CV,
  advice, one advert) goes to the model, which is given your CV, My facts, the best-fitting live
  jobs and the advert and analysis of the job in focus, and is told to answer only from that. If
  the model cannot plan, the older rule-based handlers answer. Planning costs about 15 s on a
  CPU. `python -m job_radar.cli ai-eval` runs a fixed question set (`eval/questions.json`) against
  the real model.

## API overview

Interactive docs at `/docs` (Swagger) and `/redoc`; the full reference is generated into
[`docs/API_ENDPOINTS.md`](docs/API_ENDPOINTS.md) and [`docs/openapi.json`](docs/openapi.json).
Errors always use `{"error": {"code", "message", "request_id", "details"}}`. Write / admin /
ingestion endpoints need `X-API-Key` when `JOBRADAR_API_KEY` is set.

| Group | Main endpoints (under `/api/v1`) |
|---|---|
| Employers | `GET/POST /employers`, `GET/PATCH/DELETE /employers/{id}`, `POST /employers/discover` |
| Jobs | `GET /jobs` (filters, Kenya-first, role-first, `collapse_duplicates`), `/jobs/new`, `/jobs/export.csv`, `/jobs/{id}`, `/jobs/{id}/history` |
| Hunt | `GET /hunt`, `/hunt/jobs/{id}`, `/hunt/tracker`, `/hunt/weekly-review`, `/hunt/calendar.ics`, `/hunt/applications.pdf`, `POST /hunt/applications/email`, `PUT/DELETE /hunt/decisions` |
| Digest | `GET /digest`, `POST /digest/seen` |
| Ingestion | `POST/GET /ingestion/runs`, `GET /ingestion/runs/{id}`, `GET /ingestion/employers/health` |
| Stats | `/stats/summary`, `/top-titles`, `/top-employers`, `/postings-over-time`, `/skills`, `/trends`, `/time-to-close` |
| Preferences | `GET/PUT /preferences`, `/preferences/cv`, `/preferences/hunt-profile` |
| Saved searches | `GET/PUT /saved-searches`, `DELETE /saved-searches/{id}` |
| Notifications | `GET/DELETE /notifications`, `POST /notifications/read`, `/test`, `/best-matches` |
| System | `GET /system/health` (plus `/health` and `/health/ready` probes outside `/api/v1`) |
| Admin | `DELETE /admin/jobs`, `/admin/data`, `/admin/jobs/purge` |

Regenerate the docs after changing the API: `make docs`. `API_ENDPOINTS.md` is generated from the
Pydantic `Field(examples=...)` values; never edit it by hand. `tests/test_openapi_contract.py`
fails if an endpoint, parameter or field loses its documentation.

## Data management

Everything destructive previews first (`dry_run=true`) and needs `confirm=true`:

```bash
# jobs first seen in September for one employer, cascading to their history
DELETE /api/v1/admin/jobs?from=2026-09-01&to=2026-09-30&employer_id=3&dry_run=true
DELETE /api/v1/admin/jobs?from=2026-09-01&to=2026-09-30&employer_id=3&confirm=true
# by scope: jobs | history (+ ingestion runs) | all (+ employers, decisions)
DELETE /api/v1/admin/data?scope=history&confirm=true
DELETE /api/v1/admin/data?scope=all&confirm=true&confirm_text=DELETE%20EVERYTHING
```

Your saved / applied / ruled-out marks are kept unless `include_decisions=true` (or `scope=all`).
The same operations are in **Settings → Data**, behind a confirmation dialog.

## Tests and quality

```bash
make up                  # tests need the Postgres container
uv run pytest            # creates and migrates the jobradar_test database automatically
uv run ruff check . && uv run ruff format --check .
uv run mypy              # strict
```

- The test database is migrated with Alembic (no `create_all`); override its URL with
  `JOBRADAR_TEST_DATABASE_URL`.
- Tests blank the SMTP settings and refuse to open SMTP connections, so they never send mail.
- Adapter tests use captured real payloads or clearly labelled hand-written fixtures.
- CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs lint, types, migrations-match-
  models, tests and checks that the generated API docs are current.
- Frontend: `npm run test` (Vitest), `npx tsc --noEmit`, `npx eslint src` in `../frontend`.

## Architecture and project layout

```
 phone / laptop browser ──▶ web app (frontend, :3000) ──▶ FastAPI (:8000) ──▶ PostgreSQL
                                                              │
                                              ingestion ──▶ ATS adapters ──▶ employers' sites
```

```
src/job_radar/
  main.py            app factory (CORS, middleware, routers, optional catch-up scan)
  cli.py             Typer CLI: ingest, purge, reclassify, enrich
  config/            settings, logging, database
  shared/            base model, schemas, errors, middleware, auth, pagination, preferences
  modules/
    employers/  jobs/  ingestion/  stats/  hunt/  digest/  searches/
    notifications/  preferences/  discovery/  system/  admin/  health/
                     each: router → service → repository (+ models, schemas)
    sources/         ATS adapters, HTTP fetcher (retries, per-host delay), registry
migrations/          Alembic revisions (the app never calls create_all)
scripts/             seed_employers.py, generate_api_docs.py, export_openapi.py
tests/               mirrors modules/; fixtures/ holds captured payloads
docs/                generated OpenAPI + endpoint reference
```

Rules: routers call services, services call repositories, SQL lives in repositories. `config`
and `shared` never import `modules`; modules call each other's **services**, never repositories.
New model modules must be imported in `migrations/env.py`.

Stack: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0 (sync), Alembic, PostgreSQL 16, httpx,
selectolax, pypdf, Typer, `uv`.

## Logging

JSON logs go to stdout and to `logs/app.log` (10 MB × 5). Every request / response is logged with
an `X-Request-ID` (also returned in the response header), duration, redacted headers and a
truncated body. `Authorization`, `X-API-Key`, `Cookie`, `Set-Cookie` and JSON fields named
`password`, `token`, `api_key`, `secret` are redacted. Unhandled exceptions are logged with a
stack trace and return a generic 500 envelope.

## Deploying for free

1. **Database:** a free Postgres on [Neon](https://neon.tech) or [Supabase](https://supabase.com);
   use its connection string with the `postgresql+psycopg://` scheme and `?sslmode=require`.
2. **API:** deploy the `Dockerfile` to Render, Fly.io or Railway. Set `JOBRADAR_DATABASE_URL`,
   `JOBRADAR_API_KEY`, `JOBRADAR_CORS_ORIGINS` (include your web app's URL) and
   `JOBRADAR_LOG_FORMAT=json`. The container command is
   `uvicorn --factory job_radar.main:create_app --host 0.0.0.0 --port 8000`; run
   `alembic upgrade head` as a release step.
3. **Schedule:** add the `JOBRADAR_DATABASE_URL` secret to the repo and the included `ingest.yml`
   workflow runs the CLI twice a day (and on demand).

Do not enable `JOBRADAR_CORS_ALLOW_LAN` on a hosted deployment.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| API logs "connection refused" on :5432 | Postgres container is stopped: `make up` |
| `/hunt` or another page returns 500 right after an update | Migrations are pending: `make migrate`, then restart (System health shows it) |
| Browser says "Can't reach the API" | API not running, wrong address in Settings → Connection, or origin not in `JOBRADAR_CORS_ORIGINS` |
| Phone cannot load the app | API started with `make run` instead of `make run-lan`, different Wi-Fi, laptop IP changed, or firewall blocking 3000 / 8000 |
| No e-mail arrives | Check System health → E-mail; confirm the address and the **E-mail** switch in Settings; Gmail needs an app password; slow links retry once, so allow ~30 s |
| No alert after a scan | Alerts fire only for jobs *first seen in that scan* that score at least the threshold and are undecided; **Send me my current best matches** tests the path |
| An employer shows "failing" | Open **Ingestion → Employer health**; the error is shown. A "no vacancies" watcher failing means a vacancy list may have appeared |
| Port 8000 / 3000 already in use | Another dev server is running; stop it, or the web app (`strictPort`) will refuse to start |

## Known limitations

- Some employers publish no vacancy list, only PDFs without titles, or block automated clients;
  those are inactive placeholders (the reason is in their name).
- `generic_html` scrapes one list page (no pagination) and its selectors are per employer;
  markup changes break them (the health table shows it).
- Text search is `ILIKE`; for very large datasets add a trigram / full-text index.
- Salary is only read where a posting states it, which is rare.
- There is no authentication beyond an optional API key; do not expose it to the internet as is.
