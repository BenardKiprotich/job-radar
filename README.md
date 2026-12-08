# Job Radar

**Your own private job-hunting radar.** Job Radar reads vacancies straight from employers' career
pages and public applicant-tracking-system (ATS) boards, remembers when each posting appears and
disappears, scores every job against *your* profile, and helps you work the hunt: save, apply,
follow up, prepare for interviews. It runs on your own computer. There are no accounts, nothing
is sent to a cloud service, and nothing runs in the background unless you ask for it.

![Overview page](docs/screenshots/01-overview.png)

> Built with Kenya first in mind: Kenyan jobs are listed before everything else and Nairobi gets
> its own tier. Everything is configurable, so it works for any country. See
> [Make it yours](#make-it-yours).

**Contents**

1. [What it does](#what-it-does)
2. [Requirements](#requirements)
3. [Quick start with Docker (recommended)](#quick-start-with-docker-recommended)
4. [Run it without Docker](#run-it-without-docker)
5. [Databases: what is supported](#databases-what-is-supported)
6. [Your first ten minutes](#your-first-ten-minutes)
7. [Page-by-page guide](#page-by-page-guide)
8. [Make it yours](#make-it-yours)
9. [Use it from your phone](#use-it-from-your-phone)
10. [Everyday commands](#everyday-commands)
11. [Troubleshooting](#troubleshooting)
12. [FAQ and safety](#faq-and-safety)
13. [Project layout, tests and contributing](#project-layout-tests-and-contributing)

---

## What it does

| You want to | Job Radar gives you |
|---|---|
| Stop checking dozens of career pages | One list of open jobs, refreshed when you press **Scan now** |
| Know what is new | A digest of what changed, a bell with alerts, optional e-mail |
| Not waste time on poor matches | A 0–100 fit score with the reasons, a role group, the skills the job asks for (yours versus the gap) |
| Avoid dead links | Every posting is tracked as open or closed; expired jobs are never listed |
| Keep your applications organised | A tracker with stages, notes, contacts, interviews, a checklist, follow-up days, a calendar file and a PDF of your applications |
| See the market | Postings per week, skills in demand, how long postings stay open per employer |
| Get answers in plain words | An optional **local** AI assistant (Ollama) that never sends your CV anywhere |

It collects from 17 kinds of source: Greenhouse, Lever, Ashby, Workable, SmartRecruiters,
Workday, Taleo, Oracle Recruiting Cloud, SuccessFactors, Cornerstone, BambooHR, WordPress feeds,
a configurable CSS-selector scraper that also reads PDF adverts, and a few portal-specific readers.
It identifies itself honestly, waits between requests, obeys `robots.txt` and does not try to get
around bot protection.

```
 browser ──▶ web app (:3000) ──▶ API, FastAPI (:8000) ──▶ PostgreSQL
                                        │
                        scans ──▶ source adapters ──▶ employers' public career pages
```

## Requirements

You need **one** of these two set-ups.

| | Docker route (easiest) | Manual route |
|---|---|---|
| Install | [Docker Desktop](https://docs.docker.com/get-docker/) (Windows, macOS) or Docker Engine with the Compose plugin (Linux) | [uv](https://docs.astral.sh/uv/) (it installs Python 3.13 for you), [Node.js 20+](https://nodejs.org/) or [Bun](https://bun.sh/), and PostgreSQL 16 |
| Disk | About 2 GB for the images | About 1 GB |
| Memory | 2 GB free | 1 GB free |
| Ports used | 3000 (web), 8000 (API), 5432 (database) | The same |
| Optional | `make` for the shortcuts | `make` for the shortcuts |
| Optional | [Ollama](https://ollama.com) for the AI assistant | The same |

Tested on Linux. macOS should work the same way. On Windows use Docker Desktop, or install
[WSL 2](https://learn.microsoft.com/windows/wsl/install) and follow the Linux steps inside it.
A modern browser (Chrome, Firefox, Edge, Safari) is all you need to use the app.

## Quick start with Docker (recommended)

```bash
git clone https://github.com/<owner>/job-radar.git
cd job-radar
docker compose up --build
```

The first start downloads and builds everything, which takes a few minutes. When the log
settles, open **http://localhost:3000**.

What started: a PostgreSQL database (`db`), the API (`api`, which applies the database
migrations itself) and the web app (`web`). Your data lives in a Docker volume and survives
restarts. Stop with `Ctrl+C`; start again with `docker compose up`.

Then, in a second terminal, choose how to fill it:

```bash
# A. Explore first: made-up employers, jobs, scans and tracker (nothing real is fetched)
docker compose run --rm api python scripts/seed_demo.py

# B. Real data: add ~80 example Kenyan employers, then press "Scan now" in the web app
docker compose run --rm api python scripts/seed_employers.py
#    (add --include-international for the international examples too)
```

Remove the demo data any time: `docker compose run --rm api python scripts/seed_demo.py --clear`.

Useful Docker commands:

| Command | What it does |
|---|---|
| `docker compose up -d` | Start in the background |
| `docker compose logs -f api` | Watch the API log |
| `docker compose stop` | Stop everything, keep the data |
| `docker compose down -v` | Stop and **delete the database** |
| `docker compose up --build` | Rebuild after you pull new code |

If port 5432 is already used by a PostgreSQL on your computer, start with
`JOBRADAR_DB_PORT=5433 docker compose up --build` (the app itself talks to the database inside
Docker and is not affected). To change API settings, create `backend/.env.docker` with
`JOBRADAR_*` lines, for example your mail settings; it is picked up automatically
(see [`backend/.env.example`](backend/.env.example) for every option).

## Run it without Docker

Use this if you cannot use Docker or want to develop. You need PostgreSQL running somewhere.

### 1. Get a PostgreSQL database

Pick **one**:

<details>
<summary><b>A. PostgreSQL in Docker (just the database)</b></summary>

```bash
docker compose up -d db          # from the repository root
```

Database `jobradar`, user `jobradar`, password `jobradar` on `localhost:5432`.
</details>

<details>
<summary><b>B. PostgreSQL installed on your computer</b></summary>

Install it, then create a user and a database.

```bash
# Ubuntu / Debian
sudo apt install postgresql
# macOS (Homebrew)
brew install postgresql@16 && brew services start postgresql@16
# Windows: use the installer from https://www.postgresql.org/download/windows/ or WSL
```

```bash
sudo -u postgres psql -c "CREATE USER jobradar WITH PASSWORD 'jobradar';"
sudo -u postgres psql -c "CREATE DATABASE jobradar OWNER jobradar;"
# macOS without a postgres superuser:  psql postgres -c "CREATE USER ..." (same two statements)
```

Use a stronger password if the machine is shared, and put the same one in the URL below.
</details>

<details>
<summary><b>C. A free hosted PostgreSQL (Neon, Supabase)</b></summary>

Create a project, copy its connection string and change the scheme to `postgresql+psycopg://`
and add `?sslmode=require`, for example
`postgresql+psycopg://user:password@ep-example.neon.tech/neondb?sslmode=require`.
</details>

### 2. Start the API

```bash
cd backend
cp .env.example .env              # then edit JOBRADAR_DATABASE_URL if yours differs
uv sync                           # installs Python 3.13 and the dependencies
uv run alembic upgrade head       # creates the tables  (make migrate)
uv run python scripts/seed_demo.py        # optional sample data   (make demo)
uv run python scripts/seed_employers.py   # or the real example employers (make seed)
uv run uvicorn --factory job_radar.main:create_app --reload     # (make run)
```

The API is now on http://127.0.0.1:8000 and its interactive documentation on
http://127.0.0.1:8000/docs.

### 3. Start the web app

```bash
cd frontend
npm install        # or: bun install
npm run dev        # or: bun run dev
```

Open **http://localhost:3000**. The web app finds the API on the same computer, port 8000. To
use another address set `VITE_API_BASE_URL` (copy `frontend/.env.example`) or change it later in
**Settings → Connection**.

## Databases: what is supported

**Job Radar needs PostgreSQL (16 recommended; 18 also works).** It is the only supported
database. The guide would be wrong if it promised more, so plainly:

| Database | Status | Why |
|---|---|---|
| **PostgreSQL** | Supported and tested (local install, Docker, Neon, Supabase) | The code uses PostgreSQL features |
| SQLite | **Not supported** | The code uses JSONB columns, the `~*` regular-expression operator, `date_trunc` and `pg_database_size`, and the migrations create JSONB columns |
| MySQL / MariaDB | **Not supported** | Same reasons |

Pointing `JOBRADAR_DATABASE_URL` at SQLite or MySQL will fail at the first migration. Supporting
them would mean replacing those pieces and re-testing the whole suite; it is a welcome
contribution but it has not been done. The practical options for people who do not want to
manage PostgreSQL are Docker (one command, nothing to configure) or a free hosted PostgreSQL.

To move your data between PostgreSQL servers use `make backup` (or `pg_dump -Fc`) and
`pg_restore`.

## Your first ten minutes

1. Open http://localhost:3000. The **Overview** shows totals, trends and fresh jobs.
2. Load sample data (see above) if you want something to look at, or seed the employers.
3. Press **Scan now** in the sidebar. A scan fetches every active employer. It takes a few
   minutes; progress and failures appear under **Ingestion**.
4. Open **My hunt**. Jobs are ranked and each has a fit score with the reasons.
5. Open **Settings → My hunt** and edit the role groups, technologies and exclusions so the
   ranking reflects *you*. Paste your CV into the CV box so jobs can be compared to it.
6. Open a job. Press **Save** or **Applied**. It now appears in the **Tracker**.
7. Optional: set up [e-mail alerts](backend/README.md#e-mail-alerts-gmail-example) and turn on
   the [local AI](backend/README.md#local-ai-optional).

## Page-by-page guide

The full tour, with a screenshot and a plain-words explanation of every control on every page,
is in **[docs/GUIDE.md](docs/GUIDE.md)**.

| Page | What it is for |
|---|---|
| [Overview](docs/GUIDE.md#overview) | The big picture: totals, trend, top employers, fresh jobs, skills in demand |
| [My hunt](docs/GUIDE.md#my-hunt) | Jobs ranked against your profile, with reasons |
| [Tracker](docs/GUIDE.md#tracker) | Your pipeline, notes, interviews, PDF export |
| [Assistant](docs/GUIDE.md#assistant) | Ask questions about your jobs (optional local AI) |
| [Jobs](docs/GUIDE.md#jobs) | Search and filter every open posting |
| [Job details](docs/GUIDE.md#job-details) | One posting: score, skills, history, apply helper |
| [Employers](docs/GUIDE.md#employers) | The career pages being tracked; add, detect, test |
| [Trends](docs/GUIDE.md#trends) | Postings per week, busiest employers, how long jobs stay open |
| [Ingestion](docs/GUIDE.md#ingestion) | Scan history and the health of each source |
| [System health](docs/GUIDE.md#system-health) | Is everything working? |
| [Settings](docs/GUIDE.md#settings) | Your profile, AI, alerts, connection and data clean-up |

## Make it yours

* **Your kind of job:** Settings → My hunt (role groups, technologies, exclusions, places). The
  packaged defaults suit a Java and Python backend engineer in Nairobi; change them freely. For a
  version you keep in a file, set `JOBRADAR_HUNT_PROFILE_PATH`.
* **Your employers:** Employers → **Add**, or **Detect** (paste a careers page and Job Radar
  works out the source and checks it). Many source types need only a short identifier; the table
  of identifiers is in the [backend README](backend/README.md#employers-and-sources).
* **Your country:** each employer has a country. "Kenya first" is the built-in default order
  (Kenyan jobs, with Nairobi first, then the rest); the **Jobs** and **Trends** pages also let you
  show *Outside Kenya* or *All*, and the place names that count as your city are in the hunt
  profile (`[location]`). Other countries work, but the home-region tier is Kenya's.
* **Your CV:** Settings → My hunt. It stays in your database and is used only for local matching.
* **Alerts:** e-mail and desktop pop-ups are optional and off by default.

## Use it from your phone

On the same Wi-Fi: run the API with `make run-lan` (manual route) and the web app as usual,
then open `http://<your-computer's-address>:3000` on the phone. With Docker the ports are
already published; allow ports 3000 and 8000 through your firewall and list the address in
`JOBRADAR_CORS_ORIGINS` (or set `JOBRADAR_CORS_ALLOW_LAN=true`) in `backend/.env.docker`. Use this only on a
network you trust. Details: [backend README](backend/README.md#using-it-from-your-phone-same-wi-fi).

## Everyday commands

From `backend/` (needs `make`):

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop the database container |
| `make migrate` | Apply database migrations |
| `make seed` / `make demo` / `make demo-clear` | Example employers / sample data / remove sample data |
| `make run` / `make run-lan` | API on this computer / on your network |
| `make scan` / `make scan EMPLOYER=slug` | Run a scan now, from the command line |
| `make backup` | Dump the database to `~/db-backups` |
| `make test` · `make lint` · `make typecheck` | Quality checks |

Without `make`, the commands are the `uv run …` lines shown in the [Makefile](backend/Makefile).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `port is already allocated` on 3000, 8000 or 5432 | Another program uses it. Stop it, or for the database use `JOBRADAR_DB_PORT=5433 docker compose up` |
| The page says it cannot reach the API | The API is not running, or Settings → Connection has the wrong address, or the web address is missing from `JOBRADAR_CORS_ORIGINS` |
| API log: connection refused on 5432 | The database is not running: `docker compose up -d db` |
| A page shows an error right after you updated the code | Migrations are pending: `make migrate` (Docker applies them on start) |
| `Scan now` finds nothing | You have no active employers: run the seed or add one under Employers |
| An employer shows as failing | Open **Ingestion → Employer health**; the error and a suggested fix are shown. Sites change and block automated clients; those stay inactive |
| Docker build fails downloading packages | A network problem. Run it again; the layers already built are kept |
| No e-mail arrives | See [e-mail alerts](backend/README.md#e-mail-alerts-gmail-example); Gmail needs an app password |

More in the [backend README](backend/README.md#troubleshooting).

## FAQ and safety

**Where is my data?** In your PostgreSQL database on your computer (a Docker volume if you used
Docker). Your CV and tracker never leave it. The optional AI runs on your machine through
Ollama.

**Is it safe to put on the internet?** Not as it is. There are no user accounts, only an
optional API key. Use it on your own computer or a trusted home network.

**Is scraping allowed?** Job Radar reads public pages politely: an honest `JobRadarBot`
user-agent (change it to include your contact in `JOBRADAR_SCRAPE_USER_AGENT`), a delay per
host, `robots.txt` respected, no evasion of bot protection and no paid or aggregator APIs. A
site's terms are still yours to respect; stop scanning an employer if they ask you to.

**Are the example employers complete or current?** No. They are examples checked on a given
day; boards change. Fix or add employers in the app.

**The demo data is not real, is it?** Correct. `seed_demo.py` creates fictional companies,
inactive so a scan never touches them. Remove them with `--clear`.

**Does it apply to jobs for me?** No. It helps you find, rank, prepare and track. You apply
yourself, on the employer's own site.

## Project layout, tests and contributing

```
backend/    FastAPI + PostgreSQL service, source adapters, CLI, migrations, tests
frontend/   React web app (TanStack Start, Tailwind)
docs/       This guide and its screenshots
docker-compose.yml   Database + API + web app in one command
```

Technical reference (every endpoint, configuration option and source adapter) is in the
[backend README](backend/README.md) and `http://localhost:8000/docs`.

```bash
cd backend  && make test lint typecheck     # needs the database running
cd frontend && npm test && npx tsc --noEmit && npm run lint
```

Issues and pull requests are welcome. Please keep new source adapters polite (honest user-agent,
`robots.txt`, no evasion) and add a test with a captured, clearly labelled payload.

## Licence

[MIT](LICENSE).
