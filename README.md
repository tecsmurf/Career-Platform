<div align="center">

# Career Platform

**Your job search, finally organised.**

A full-stack job application tracker that keeps every application in one pipeline, reads your inbox for status changes (only with your approval), and drafts tailored applications from your own resume.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)](https://vite.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Features](#-features) ·
[Screenshots](#-screenshots) ·
[Quick start](#-quick-start) ·
[Configuration](#%EF%B8%8F-configuration) ·
[API](#-api-reference) ·
[Deployment](#-deployment) ·
[Contributing](#-contributing)

<br />

<img src="docs/screenshots/dashboard.png" alt="Career Platform dashboard" width="900" />

</div>

---

## Why Career Platform?

Job hunting at scale gets messy fast. You apply to dozens of companies across job boards, company sites and referrals. Interview invites sit in your inbox while your spreadsheet still says *Applied*, and rejections go unnoticed for days.

Career Platform gives you a single source of truth for the whole search:

- **One pipeline** for every application, with live stats and a list or board view.
- **Inbox awareness** that spots confirmations, interviews, offers and rejections, and suggests updates you approve.
- **An Apply Assistant** that scores your fit for a posting and drafts a tailored resume, cover letter and answers, using only facts from your own profile.

Nothing changes, and nothing is ever sent, without you.

---

## ✨ Features

### 📋 Application tracker
- Add, edit and delete applications with company, role, status, location, salary range, link, dates and notes.
- Track each application through **Saved → Applied → Interview → Offer / Rejected**.
- Dashboard stats: totals, in-progress count, interviews, offers and response rate.
- Search by company or role, filter by status, sort and paginate.

### 📬 Email intelligence
- Connect **Gmail** (with an App Password) or **any IMAP mailbox**.
- Read-only sync: nothing is sent, deleted or marked as read, and only job-related email is kept.
- Detects application confirmations, interview invites, offers, rejections, recruiter outreach and job alerts.
- Extracts company, role, salary and link, using only values that literally appear in the email.
- Every finding becomes a **suggestion** you can edit, accept or ignore.
- Optional AI refinement with OpenAI, validated by the same rules.

→ [How the email integration works](docs/email-integration.md)

### 🧭 Apply Assistant
- Add a posting by **https link or pasted text**, or follow a company's public **Greenhouse, Lever or Ashby** board.
- Posting analysis, **fit score** against your resume, and verified **company research**.
- One click prepares a **tailored resume, cover letter, application answers** and an email to a contact named in the posting.
- A **fabrication guard** rejects any skill, number, degree, name or link that isn't in your own facts.
- Review, edit and approve the exact version you read; then send it yourself and mark it sent to update the tracker.
- Upload your base resume as **PDF, DOCX or TXT**. Works fully without AI; with an OpenAI key it can polish drafts within strict per-user and global budgets.

→ [How the Apply Assistant works](docs/apply-assistant.md)

### 🗞️ Daily job listings
- A public **/jobs** page with fresh openings in **India** and **remote** roles, refreshed every day. No account needed to browse.
- Sources are official or public APIs only: **Adzuna India** (free key), **Jobicy** remote jobs, and company **Greenhouse / Lever / Ashby** boards filtered to India.
- Duplicates across sources are shown once; closed and old postings are removed automatically.
- **Save to tracker** adds a listing to your tracker as "Saved". You always apply on the original posting.

→ [How daily job listings work](docs/job-listings.md)

### 🔐 Accounts and security
- JWT authentication with **bcrypt** password hashing.
- **Email verification and password reset** with single-use 6-digit codes, sent through Brevo's HTTPS API (optional).
- **Token-bucket login rate limiting** per account and per client IP, with optional Redis storage.
- Mailbox credentials are verified before they're saved, then **encrypted at rest** (Fernet, bound to your account).
- SSRF-safe networking: DNS is resolved once, private networks are refused, and the vetted IP is pinned while TLS is verified.
- Untrusted content (emails, postings, web pages) is treated as data, and text aimed at AI tools is flagged and kept out of drafting.

→ [Email verification & password reset](docs/email-verification.md) · [Login rate limiting](docs/login-rate-limiting.md)

---

## 📸 Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/login.png" alt="Sign-in page" /></td>
    <td width="50%"><img src="docs/screenshots/dashboard.png" alt="Dashboard with stats and application list" /></td>
  </tr>
  <tr>
    <td align="center"><b>Sign in</b></td>
    <td align="center"><b>Dashboard: stats and application list</b></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/board.png" alt="Board view with email intelligence" /></td>
    <td width="50%" align="center"><img src="docs/screenshots/mobile.png" alt="Mobile dashboard" width="260" /></td>
  </tr>
  <tr>
    <td align="center"><b>Board view and email intelligence</b></td>
    <td align="center"><b>Mobile</b></td>
  </tr>
</table>

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend · React 19 + Vite"]
        UI["Tracker · Email intelligence · Apply Assistant"]
    end

    subgraph API["Backend · FastAPI"]
        AUTH["/api/auth<br/>JWT · verification · rate limits"]
        JOBS["/api/jobs<br/>CRUD · search · stats"]
        EMAIL["/api/email<br/>connect · sync · review"]
        APPLY["/api/apply<br/>postings · fit · drafts · boards"]
    end

    DB[("PostgreSQL<br/>SQLAlchemy 2.0 async")]
    INBOX["Gmail / IMAP<br/>read-only, verified TLS"]
    BOARDS["Greenhouse · Lever · Ashby<br/>public job boards"]
    OPENAI["OpenAI<br/>optional"]
    BREVO["Brevo<br/>optional"]

    UI -- "REST + JWT (Axios)" --> API
    AUTH & JOBS & EMAIL & APPLY --> DB
    EMAIL --> INBOX
    APPLY --> BOARDS
    EMAIL -. AI extraction .-> OPENAI
    APPLY -. draft polish .-> OPENAI
    AUTH -. codes by email .-> BREVO
```

---

## 🛠️ Tech stack

| Layer | Technology |
|---|---|
| **Frontend** | React 19, Vite 8, React Router 7, Axios, vanilla CSS with design tokens |
| **Backend** | FastAPI, Uvicorn, Pydantic v2, pydantic-settings |
| **Database** | PostgreSQL 16 via SQLAlchemy 2.0 (async, asyncpg); SQLite (aiosqlite) for local runs and tests |
| **Auth & security** | python-jose (JWT), bcrypt, cryptography (Fernet), token-bucket rate limiting, optional Redis |
| **Email** | IMAP over verified TLS (Gmail App Passwords and generic IMAP), Brevo HTTPS API for account email |
| **Documents & parsing** | BeautifulSoup + lxml, pypdf, python-docx, dnspython, httpx |
| **AI (optional)** | OpenAI (`gpt-4o-mini` by default) |
| **Testing & tooling** | pytest + pytest-asyncio, `node:test`, oxlint |
| **Infrastructure** | Docker, Docker Compose, Render (API), Vercel (frontend), Neon (Postgres) |

---

## 🚀 Quick start

### Prerequisites

- **Python** 3.11+ (3.12 recommended)
- **Node.js** 20.19+ or 22.12+ (required by Vite 8)
- **Docker** (optional, for PostgreSQL or the full stack)

### Option 1: Docker Compose (one command)

```bash
git clone https://github.com/tecsmurf/Career-Platform.git
cd Career-Platform
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/health |

### Option 2: Run locally

**1. Database.** Start PostgreSQL, or skip this step and use SQLite (see below).

```bash
docker run -d --name career_db \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=career_platform \
  -p 5432:5432 postgres:16-alpine
```

**2. Backend**

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env              # then edit the values
uvicorn app.main:app --reload --port 8000
```

> **Zero-setup option:** set `DATABASE_URL=sqlite+aiosqlite:///./local.db` in `backend/.env` to run without PostgreSQL. Tables are created automatically on startup.

**3. Frontend**

```bash
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

The frontend talks to `http://localhost:8000` by default. Set `VITE_API_URL` to point it elsewhere.

---

## ⚙️ Configuration

The backend reads its settings from environment variables (or `backend/.env`). [`backend/.env.example`](backend/.env.example) lists every option with its default.

### Core

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | ✅ | Async SQLAlchemy URL, e.g. `postgresql+asyncpg://user:pass@host:5432/db` or `sqlite+aiosqlite:///./local.db` |
| `SECRET_KEY` | ✅ in production | JWT signing key. Generate with `openssl rand -hex 32`. The app refuses to boot in production without a strong one. |
| `ENVIRONMENT` | | `development` (default) or `production` (turns on safety checks) |
| `ALLOWED_ORIGINS` | Recommended | Comma-separated exact frontend origins for CORS |
| `EMAIL_ENCRYPTION_KEY` | Recommended | Fernet key(s) for stored mailbox credentials. Comma-separate to rotate. Derived from `SECRET_KEY` if empty. |

### Optional features

| Variable | Description |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Enables AI email extraction and cover-letter polish. Everything works without it. |
| `BREVO_API_KEY`, `MAIL_FROM_ADDRESS`, `MAIL_FROM_NAME` | Turns on email verification and password reset. Off until both the key and a verified sender are set. |
| `CLIENT_IP_HEADER` | Header your edge proxy overwrites with the real client IP (e.g. `CF-Connecting-IP`). Enables per-IP limits in production. |
| `RATE_LIMIT_BACKEND`, `REDIS_URL` | `memory` (default, single process) or `redis` for multiple workers. |
| `APPLY_ENABLED`, `APPLY_AI_*` | Apply Assistant kill switch and AI budgets (per user per day, all users per month). |
| `EMAIL_SYNC_*` | Sync window, message cap, cooldown and time budget. |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Free Adzuna key: adds India job listings to /jobs. Without it, listings come from Jobicy and company boards. |
| `LISTINGS_CRON_TOKEN` | Secret for the daily refresh call from GitHub Actions (set the same value as the `LISTINGS_CRON_TOKEN` Actions secret). |
| `LISTINGS_*`, `JOBICY_*` | Listings kill switch, refresh interval, company boards, max age and size. See `backend/.env.example`. |

### Frontend

| Variable | Description |
|---|---|
| `VITE_API_URL` | Backend base URL. Defaults to `http://localhost:8000`. |

---

## 📜 Scripts

**Frontend** (`frontend/`)

| Command | What it does |
|---|---|
| `npm run dev` | Start the Vite dev server with hot reload |
| `npm run build` | Build for production into `dist/` |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | Lint with oxlint |
| `npm test` | Run unit tests with `node:test` |

**Backend** (`backend/`)

| Command | What it does |
|---|---|
| `uvicorn app.main:app --reload` | Start the API with auto-reload |
| `pytest` | Run the test suite |

---

## 🧪 Testing

```bash
# Backend
cd backend
pytest -v                         # auth, verification & reset, jobs, rate limiting, email, Apply Assistant
pip install pymap && pytest       # adds integration tests against a real IMAP server

# Frontend
cd frontend
npm test
```

Highlights of what the suites cover:

- **Email:** SSRF (private hosts, DNS rebinding), TLS verification, credential leakage in responses and logs, cross-user isolation, idempotent sync, malformed and oversized mail, and review races.
- **Account email:** sign-up, sign-in and reset flows, wrong, expired and parallel code guesses, cooldowns and caps under concurrency, and token invalidation, using a fake mailer.
- **Rate limiting:** an injected clock (no sleeps) checks bursts, refill, caps and last-token races across threads, asyncio and Redis Lua.

Redis-backed limiter tests run automatically when `redis-server` is on your `PATH` (or set `REDIS_TEST_URL`).

---

## 📡 API reference

Interactive docs are served at **`/docs`** (Swagger UI) and **`/redoc`** when the backend is running. All routes live under `/api`.

<details>
<summary><b>Authentication</b> (<code>/api/auth</code>)</summary>

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET` | `/api/auth/config` | Which account-email features are on | |
| `POST` | `/api/auth/register` | Create an account (emails a code when verification is on) | |
| `POST` | `/api/auth/login` | Sign in and get a JWT | |
| `POST` | `/api/auth/verify-email` | Ticket + 6-digit code → JWT | |
| `POST` | `/api/auth/resend-verification` | Send a new verification code | |
| `POST` | `/api/auth/forgot-password` | Request a reset code | |
| `POST` | `/api/auth/reset-password` | Reset the password and end other sessions | |
| `GET` | `/api/auth/me` | Current user profile | 🔒 |

</details>

<details>
<summary><b>Jobs</b> (<code>/api/jobs</code>)</summary>

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET` | `/api/jobs` | List jobs (`status`, `search`, `page`, `per_page`, `sort_by`, `order`) | 🔒 |
| `POST` | `/api/jobs` | Create a job | 🔒 |
| `GET` | `/api/jobs/stats` | Application statistics | 🔒 |
| `GET` | `/api/jobs/{id}` | Get one job | 🔒 |
| `PUT` | `/api/jobs/{id}` | Update a job | 🔒 |
| `DELETE` | `/api/jobs/{id}` | Delete a job | 🔒 |
| `GET` | `/api/listings` | Fresh job openings (`q`, `location`, `remote`, `source`, `page`) | — |
| `GET` | `/api/listings/status` | Last refresh time and counts per source | |
| `POST` | `/api/listings/{id}/save` | Copy a listing into your tracker as "Saved" | 🔒 |
| `POST` | `/api/listings/refresh` | Start a refresh (daily cron, `X-Listings-Token` header) | cron token |

</details>

<details>
<summary><b>Email intelligence</b> (<code>/api/email</code>)</summary>

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET` | `/api/email/status` | Connection and sync status (never credentials) | 🔒 |
| `POST` | `/api/email/connect` | Verify mailbox credentials, then store them encrypted | 🔒 |
| `POST` | `/api/email/test` | Re-verify the stored connection | 🔒 |
| `POST` | `/api/email/sync` | Bounded, idempotent sync → suggestions | 🔒 |
| `POST` | `/api/email/disconnect` | Revoke credentials (jobs are kept) | 🔒 |
| `GET` | `/api/email/messages` | Job-related emails (metadata) | 🔒 |
| `GET` | `/api/email/messages/{id}` | One email as plain text | 🔒 |
| `GET` | `/api/email/suggestions` | Suggestions awaiting review | 🔒 |
| `POST` | `/api/email/suggestions/{id}/accept` | Approve (with edits) → create or update a job | 🔒 |
| `POST` | `/api/email/suggestions/{id}/dismiss` | Ignore a suggestion | 🔒 |

</details>

<details>
<summary><b>Apply Assistant</b> (<code>/api/apply</code>)</summary>

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET` | `/api/apply/status`, `/api/apply/overview` | Feature status, AI budget and counts | 🔒 |
| `GET` `PUT` | `/api/apply/profile` | Targets, links and skills | 🔒 |
| `GET` `PUT` | `/api/apply/resume` | Base resume (versioned) | 🔒 |
| `POST` | `/api/apply/resume/upload` | Upload PDF, DOCX or TXT → text | 🔒 |
| `GET` `POST` | `/api/apply/postings` | List postings, or add one by link or pasted text | 🔒 |
| `GET` | `/api/apply/postings/{id}` | Analysis, fit, company research and contacts | 🔒 |
| `POST` | `/api/apply/postings/{id}/refresh` · `track` · `archive` · `restore` | Re-score, add to tracker, archive or restore | 🔒 |
| `POST` | `/api/apply/postings/{id}/prepare` | Tailored resume, cover letter, answers and email | 🔒 |
| `GET` | `/api/apply/packages`, `/api/apply/packages/{id}` | List or review application packages | 🔒 |
| `PATCH` | `/api/apply/packages/{id}` | Edit a package (voids an earlier approval) | 🔒 |
| `POST` | `/api/apply/packages/{id}/approve` · `reject` · `mark-sent` | Approve the exact version reviewed, reject, or mark as sent | 🔒 |
| `GET` `POST` | `/api/apply/sources` | List or follow public job boards | 🔒 |
| `DELETE` | `/api/apply/sources/{id}` | Stop following a board | 🔒 |
| `POST` | `/api/apply/sources/{id}/run` | Check a board for new postings now | 🔒 |

</details>

<details>
<summary><b>Health</b></summary>

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check |

</details>

---

## 📁 Project structure

```
Career-Platform/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifespan
│   │   ├── api/                 # Routers: auth, jobs, email_sync, apply, health
│   │   ├── core/                # Config, encryption, rate limiting, token buckets
│   │   ├── database/            # Async engine, sessions, table creation
│   │   ├── models/              # SQLAlchemy models (users, jobs, email, apply, auth)
│   │   ├── schemas/             # Pydantic request/response models
│   │   └── services/
│   │       ├── auth_service.py  # Password hashing, JWT, user lookup
│   │       ├── email_auth.py    # Verification and reset codes
│   │       ├── mailer.py        # Brevo HTTPS mailer
│   │       ├── job_service.py   # Job CRUD, search and stats
│   │       ├── email/           # Providers, IMAP transport, parsing, classifier, sync, review
│   │       └── apply/           # Fetching, analysis, fit, research, tailoring, guard
│   ├── tests/                   # pytest suites
│   ├── .env.example
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.jsx              # Routes (public and protected)
│   │   ├── api.js               # Axios client with JWT interceptor
│   │   ├── pages/               # Auth pages, dashboard, apply/* pages
│   │   ├── components/          # Job cards and forms, email panel, navigation, UI parts
│   │   ├── hooks/               # Auth, auth config, countdown, reduced motion
│   │   ├── lib/                 # UI helpers with unit tests
│   │   └── index.css            # Design tokens and global styles
│   ├── vercel.json              # SPA rewrites for Vercel
│   ├── package.json
│   └── Dockerfile
├── mcp_servers/email_reader/    # Standalone MCP email reader (not used by the web app)
├── docs/                        # Feature deep-dives and screenshots
├── Dockerfile                   # Backend image used for Render
└── docker-compose.yml           # PostgreSQL + backend + frontend
```

---

## ☁️ Deployment

The reference deployment runs entirely on free tiers:

| Component | Platform | Notes |
|---|---|---|
| Database | [Neon](https://neon.tech) | Serverless PostgreSQL. A `?sslmode=require` URL is handled for asyncpg automatically. |
| Backend | [Render](https://render.com) | Built from the root [`Dockerfile`](Dockerfile). Set `ENVIRONMENT=production`, `DATABASE_URL`, `SECRET_KEY`, `ALLOWED_ORIGINS`, and ideally `EMAIL_ENCRYPTION_KEY` and `CLIENT_IP_HEADER=CF-Connecting-IP`. |
| Frontend | [Vercel](https://vercel.com) | Root directory `frontend`, build `npm run build`, output `dist`. Set `VITE_API_URL` to the Render URL. [`vercel.json`](frontend/vercel.json) handles SPA routing. |

**Production checklist**

- [ ] `ENVIRONMENT=production` and a strong, unique `SECRET_KEY`
- [ ] `ALLOWED_ORIGINS` pinned to your frontend URL
- [ ] `EMAIL_ENCRYPTION_KEY` set, so rotating `SECRET_KEY` doesn't invalidate stored mailbox credentials
- [ ] `CLIENT_IP_HEADER` set if you sit behind a proxy, so per-IP login limits are active
- [ ] `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` if you run more than one worker
- [ ] Brevo key and verified sender, if you want email verification and password reset

---

## 🗺️ Roadmap

- [ ] Analytics: application funnel, response rates and time-to-response
- [ ] Calendar sync for interview dates
- [ ] Browser extension to save a posting in one click
- [ ] Follow-up reminders and notifications
- [ ] Outlook / Microsoft 365 support (needs OAuth, since Microsoft disabled IMAP basic auth)
- [ ] Background workers for email sync

---

## 🤝 Contributing

Contributions are welcome.

1. Fork the repository and create a branch: `git checkout -b feature/my-change`
2. Make your change, with tests where it makes sense.
3. Run the checks:
   ```bash
   cd backend && pytest
   cd ../frontend && npm run lint && npm test
   ```
4. Commit with a clear message (e.g. `feat(apply): add Workable boards`) and open a pull request describing what changed and why.

Found a security issue? Please don't open a public issue. Contact the maintainer privately through GitHub instead.

---

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">
<sub>Built with FastAPI and React by <a href="https://github.com/tecsmurf">@tecsmurf</a>.</sub>
</div>
