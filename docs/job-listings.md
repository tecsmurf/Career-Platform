# Daily job listings — how it works

A public page at **`/jobs`** shows fresh openings (no sign-in needed). Signed-in users can
**Save to tracker**, which adds the job to their tracker as "Saved". Everyone applies on the
original posting.

**Sources** (official APIs or public job-board APIs only — no scraping):

| Source | Coverage | Key | Terms we follow |
|---|---|---|---|
| [Adzuna](https://developer.adzuna.com) | India, all sectors, newest first | free `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` | every listing shows a "Jobs by Adzuna" label linked to Adzuna |
| [Jobicy](https://github.com/Jobicy/remote-jobs-api) | remote jobs open to APAC / anywhere | none | credited, links to the Jobicy job page, polled once a day |
| Company boards (Greenhouse / Lever / Ashby) | companies in `LISTINGS_BOARDS`; only India locations kept | none | links to the company's own posting |

Not used on purpose: LinkedIn, Naukri, Indeed (their terms forbid scraping), Remotive (its
terms forbid using its jobs to collect sign-ups) and Arbeitnow (EU-only, commercial use is paid).

**Refresh** (`backend/app/services/listings/refresh.py`): reads every feed, upserts by
`(source, id)`, hides the same opening seen from two sources, drops company-board postings
that have closed, deletes listings older than 30 days and caps the table at 5,000 rows.
A failing feed is logged in `listing_refresh_runs` and leaves its listings in place.

**Schedule:** Render's free plan sleeps when idle, so three things trigger a refresh,
at most once per `LISTINGS_REFRESH_HOURS` (24):
1. an hourly check inside the backend while it is awake;
2. `.github/workflows/daily-listings.yml` at 06:00 IST, which wakes the backend and calls
   `POST /api/listings/refresh` with the `X-Listings-Token` header;
3. a visitor opening `/jobs` when the feed is older than a day.

**Setup:** on Render set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` and `LISTINGS_CRON_TOKEN`
(any long random string); in GitHub add the same token as the Actions secret
`LISTINGS_CRON_TOKEN`. Without an Adzuna key the feed still runs with Jobicy and the
company boards.

