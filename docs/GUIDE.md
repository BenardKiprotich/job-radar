# Job Radar: page-by-page guide

This guide walks through every page of the web app, from the Overview to Settings. The pictures
use the **made-up sample data** (`seed_demo.py`), so every company in them is fictional. Yours will
show real employers after your first scan.

Not installed yet? Start with the [README](../README.md).

**Contents:** [The layout](#the-layout) · [Overview](#overview) · [My hunt](#my-hunt) ·
[Tracker](#tracker) · [Assistant](#assistant) · [Jobs](#jobs) · [Job details](#job-details) ·
[Employers](#employers) · [Trends](#trends) · [Ingestion](#ingestion) ·
[System health](#system-health) · [Settings](#settings) · [On a phone](#on-a-phone) ·
[A weekly routine](#a-weekly-routine) · [Words used in the app](#words-used-in-the-app)

---

## The layout

![The Overview page with the sidebar](screenshots/01-overview.png)

* **Sidebar (left).** Three groups: **Hunt** (Overview, My hunt, Tracker, Assistant), **Browse**
  (Jobs, Employers, Trends) and **System** (Ingestion, System health, Settings). Small numbers on
  *My hunt* and *Tracker* show what needs your attention. **Collapse** shrinks the sidebar to
  icons.
* **Scan now (sidebar).** Starts a scan of every active employer. Nothing runs in the background
  unless you press this, run `make scan`, or schedule it yourself.
* **Status light (sidebar, bottom).** "All systems working" turns amber or red when the API,
  database, a scan or a source needs attention. Click it to open System health. It also shows
  which API address the page is using.
* **Search box (top, `Ctrl K`).** Jump to any page or job from the keyboard.
* **Bell (top).** Alerts about new matches and broken sources. Empty until you have scanned.

  ![Notification bell](screenshots/21-notifications.png)
* **Sun icon (top).** Switch between the dark and light theme.
* **Round button (bottom right).** Opens the assistant from any page.

---

## Overview

![Overview](screenshots/01-overview.png)

The big picture. Use the **Kenya / All regions** switch and the **date range** at the top right
to change what the numbers cover.

* **Five tiles:** open jobs, new in the last 24 hours, open outside your home region, jobs that
  closed today, and active employers.
* **Finish setting up:** a short checklist (track some employers, run your first scan, review
  your CV, tune your role profile). Each item links to the right place; **Dismiss** hides it.
* **What changed:** what is new since you last pressed **Mark as seen**, plus interviews this
  week.
* **Best matches to look at:** the highest-scoring open jobs you have not decided on. **Send me
  these** e-mails them to you if you set up mail.
* Further down: **Postings over time**, **Top titles**, **Top employers**, **Fresh on the
  radar** and **Skills mentioned in postings** (which technologies the adverts ask for most).

## My hunt

![My hunt](screenshots/02-hunt.png)

The page you will use most. Every open job is analysed against your profile and listed best
first, each with a **fit score** (0–100) and the reasons.

* **Tiles:** *To review* (matching your filters now), *Closing within 7 days*, *Saved*,
  *Applied*, and *Outside your criteria* (hidden by your own rules, with the reason stated).
* **Top toolbar:** *Saved searches* (reload a set of filters), *Save this search*, *Sort*,
  *Compact view* and *Export CSV*.
* **Filters (left):** status (confirmed open, can't be verified, closing within 7 days, no
  closing date) and role group. Groups with no jobs are greyed out.
* **Apply this week:** your best matches closing in the next seven days.
* **Each job card:** the fit score, role group, **CV match** percentage, your stage if you saved
  it, the skills the job asks for (the ones on your list first, the gap marked *Also asks for*),
  the reasons for the score, closing and posted dates, and buttons: preview, **Save**, **Applied**,
  **Rule out**, **Hide** (hides that employer from My hunt), and **Apply** (opens the employer's own posting).
* **"Confirmed open"** means the job is on the employer's page, was seen recently and is not past
  its deadline. Anything else is "can't be verified", with the reason.
* **Keyboard:** `j` / `k` move, `s` save, `a` applied, `r` rule out, `o` open the posting,
  `p` preview.
* Ruling out a job teaches the ranking: similar titles rank lower, saved ones rank higher. Saving
  a job that your rules filtered out overrides the rule and says which rule it was.

## Tracker

![Tracker](screenshots/03-tracker.png)

Your pipeline from first interest to offer.

* **Tiles:** in your pipeline, follow-ups due, waiting 14+ days with no news, interviews ahead,
  offers.
* **Upcoming dates:** deadlines, follow-up days and interviews in date order.
* **Board columns:** **Saved**, **Applied**, **Interview**, plus Offer and Rejected as they
  fill. Each card shows the closing date, a **follow-up** day, a note, a stage selector and a
  **Details** section for contacts, interviews and a preparation checklist.
* **View description:** reads the saved advert, even after the job has closed and left the Jobs
  list.
* **Top right:** a filter by stage, **Export PDF** (a landscape A4 table of your applications:
  employer, job, location, date applied, closing day, status and note), **Email PDF** (sends it as
  an attachment through your mail settings) and **Calendar (.ics)** (your follow-ups and
  interviews for any calendar app).

## Assistant

![Assistant](screenshots/04-assistant.png)

Optional. It needs the **local AI** switched on (Settings → AI) and [Ollama](https://ollama.com)
installed on your own computer; nothing is sent to the internet. Until then the page says
"Local AI is off" with a link to the setting.

When on, you can ask things such as "which jobs did I apply for?", "what closes this week?" or
"how well does this advert fit my CV?". The **About** menu chooses what the answer is about:
all your jobs, or one job. For questions about your own data the answers come from your
database, not from the model's memory. See the [local AI notes](../backend/README.md#local-ai-optional).

## Jobs

![Jobs](screenshots/05-jobs.png)

Every open posting in one searchable table. Closed and expired jobs are never listed here.

* **Region buttons:** *Kenya first* (default: Kenyan jobs on top, others after a divider),
  *Kenya only*, *Outside Kenya*.
* **Search box, employer and location filters.**
* **More filters & view** opens more controls:

  ![More filters](screenshots/17-jobs-filters.png)

  employment type, first seen (today, this week…), fold duplicate postings, show jobs related to
  your role first, work arrangement, and the sort order.
* **Saved searches** and **Export CSV** at the top.
* **Columns:** job, location, posted, closes, tags (*Your role*, *New*, a warning icon when
  something looks off), when you first saw it, and an eye icon to preview.

## Job details

![Job details](screenshots/06-job-details.png)

Click a job anywhere to open it.

* **Description:** the advert text as the employer published it.
* **Fit:** the score and the reasons, the experience level asked, your **CV match**, the skills
  on your list, and the other required skills (your gap).
* **Requirements and eligibility:** with the local AI on, the advert is read and each
  requirement is checked against *your facts* (degree, jobs and dates, technologies). Off by
  default.
* **Apply:** **CV for this job (PDF)** is your CV with the lines that fit this job moved up;
  nothing is added or reworded. **Cover letter (PDF)** uses only lines from your CV.
  **Prepare questions** drafts interview preparation (needs the AI).
* **View posting** (top right) opens the original advert on the employer's site.
* Further down: the history of the posting when the employer edited it.

## Employers

![Employers](screenshots/07-employers.png)

The career pages being tracked.

* **Add employer** opens the form:

  ![Add employer](screenshots/18-employer-add.png)

  Give a name, a careers URL, the **ATS type** (the kind of job board) and its identifier. The
  **Detect** button reads the careers page, works out the board and checks it live, so you rarely
  type the identifier by hand. The table of identifiers is in the
  [backend README](../backend/README.md#employers-and-sources).
* **Employer inbox:** paste any careers page and press **Add and check**; it tells you whether
  it is a supported board and how many jobs it lists, before anything is tracked.
* **Table:** employer, ATS type, country, status (*Active* or *Paused*), and when it was updated.
  The icons on the right let you run a single employer, edit it, or delete it.
* **Filters:** by text, status and ATS type.

## Trends

![Trends](screenshots/08-trends.png)

How the market and your own search are moving. The **Kenya / Outside Kenya / All** switch
changes the scope.

* **My applications:** applied, reached interview, offers, and the typical wait for an answer.
* **By employer** and **Applications per week.**
* **Market:** new postings, closed postings, new this week and the busiest employer; then
  **New and closed postings per week**, **Busiest employers** (new postings per week, top 8),
  **How long postings stay open** per employer, and **Open jobs by role group**. The history
  builds up as you keep scanning, so a first-day install shows little.

## Ingestion

![Ingestion](screenshots/09-ingestion.png)

What the scanner did, and whether each source is healthy.

* **Run full scan** does the same as **Scan now**.
* **Employer health:** one row per employer with its last fetch, last success, open jobs and
  recent runs. A broken source shows a plain-words reason and a suggested fix, and a **Test**
  button fetches it right now without storing anything.
* **Runs:** every scan with its status, start time, duration, employers attempted or failed,
  and jobs found, new and closed. Click a run to see each employer:

  ![A scan run](screenshots/20-ingestion-run.png)

A failed fetch never closes jobs, and a suspiciously small result never closes a whole board;
see [How freshness works](../backend/README.md#how-freshness-works).

## System health

![System health](screenshots/10-system.png)

A single page that answers "is everything working?". Each card is one check:

API, database, database schema (are all migrations applied?), scanning (is the data fresh?),
employer sources, e-mail (does the mail login work), desktop pop-ups and disk space. The tiles at
the top count what is working, needs attention, failing or switched off by you. It re-checks every
minute; **Re-check now** forces it.

## Settings

Changes save as soon as you press **Save** or flip a switch. There are five tabs.

### My hunt

![Settings: My hunt](screenshots/11-settings-hunt.png)

* **Your role profile:** the keywords that mark a job as "your role". Open **Advanced: edit the
  hunt profile (TOML)** to change role groups, technologies, exclusions and places in full.
  **Restore** goes back to the packaged defaults.
* **Old postings without a closing date:** hide postings older than 30 days, 2 months, 3 months,
  6 months, or never; or enter your own number of days.
* **Your CV:** paste your CV. It is used only for the local CV-match percentages. A **fictional
  sample CV** is loaded until you replace it.
* **Hidden from My hunt:** employers or title words you muted.

### AI

![Settings: AI](screenshots/12-settings-ai.png)

* **Use local AI:** the switch. The badge says whether Ollama is reachable.
* **Models and address:** which Ollama models read and chat, and the embedding model, and the
  Ollama address (default `http://localhost:11434`).
* **Analyse jobs:** read new or changed adverts in the background.
* **My facts:** your degree, jobs with dates and the technologies you confirmed, which is what
  "do I meet this requirement" is checked against.

### Scans & alerts

![Settings: Scans and alerts](screenshots/13-settings-scans.png)

* **Scan freshness:** warn when the last scan is older than N hours, and optionally run one scan
  automatically when the API starts if the last one is stale.
* **Notifications:** alert for new jobs scoring at least N (0 = off), alert when a source breaks,
  an optional system pop-up, optional e-mail with the address to send to, **Send a test
  notification**, and **Send me my current best matches**.
* E-mail needs mail-server settings in the API's environment first; see
  [e-mail alerts](../backend/README.md#e-mail-alerts-gmail-example).

### Connection

![Settings: Connection](screenshots/14-settings-connection.png)

* **API address:** where this page finds the API. The default is the same computer, port 8000.
  Saved in this browser only.
* **API key:** only needed if the server was started with `JOBRADAR_API_KEY`. Stored in this
  browser only; do not treat it as a secret on a shared computer.

### Data

![Settings: Data](screenshots/15-settings-data.png)

Clean-up tools. Every action shows a **Preview** of what it would remove before you confirm, and
none can be undone.

* **Delete jobs** by date range, employer and status.
* **Purge closed** jobs older than a date.
* **Wipe data** (history or everything, after typing a confirmation phrase).
* Your saved and applied marks are kept unless you tick the box that includes them.

---

## On a phone

![My hunt on a phone](screenshots/16-mobile-hunt.png)

The same app works in a phone browser; the tools move behind a menu. See
[Use it from your phone](../README.md#use-it-from-your-phone).

## A weekly routine

1. **Scan now** (Monday morning is typical).
2. **Overview →** *What changed*, then **Mark as seen**.
3. **My hunt:** work the *Apply this week* strip, then the top of the list. Press **Save**,
   **Applied** or **Rule out** so the ranking keeps learning.
4. **Tracker:** deal with follow-ups due and anything waiting 14+ days.
5. **Ingestion:** glance at *Employer health*; fix or pause anything that keeps failing.
6. When you apply to several jobs, **Export PDF** or **Email PDF** keeps a clean record.

## Words used in the app

| Term | Meaning |
|---|---|
| **ATS** | Applicant tracking system: the software an employer uses to publish jobs (Greenhouse, Workday, Taleo…) |
| **Scan / ingestion** | One pass that reads every active employer's page |
| **Fit score** | 0–100 match between a job and your profile, with reasons |
| **CV match** | How many of the job's skills appear in your CV |
| **Role group** | The category a title falls into (for example *Java Backend Development*) |
| **Confirmed open** | On the employer's page, seen recently and not past its deadline |
| **Ruled out / Hidden** | Rules you set; those jobs move to *Outside your criteria* with the reason |
| **Source** | One employer's careers page or board |
| **Paused** | An employer excluded from scans |
