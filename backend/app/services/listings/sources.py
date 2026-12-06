"""
Job-listing sources. Each one is an official API or a documented public
job-board API; nothing here scrapes a website.

    adzuna      https://developer.adzuna.com    India search API, free key required.
                Terms: every listing shown must carry an "Adzuna" label linked to Adzuna.
    jobicy      https://jobicy.com/api/jobs     remote jobs, no key. Terms: keep Jobicy
                credited and link to the Jobicy job URL; poll at most hourly.
    greenhouse / lever / ashby                  a company's own public board (no key);
                only openings located in India are kept.

Every source returns ``ListingItem``s; parsing is tolerant (bad rows are
skipped, never guessed at) and values are length-capped.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

from app.services.apply.discovery import (
    DiscoveryError, DiscoveryProvider, fetch_board,
)
from app.services.apply.extract import html_to_text
from app.services.apply.fetcher import JSON_TYPES, FetchError, SafeFetcher

ADZUNA_HOST = "api.adzuna.com"
JOBICY_HOST = "jobicy.com"

# Where each source is credited in the UI.
SOURCE_INFO: dict[str, dict[str, str]] = {
    "adzuna": {"label": "Adzuna", "url": "https://www.adzuna.in/"},
    "jobicy": {"label": "Jobicy", "url": "https://jobicy.com/"},
    "greenhouse": {"label": "Company careers page", "url": "https://www.greenhouse.com/"},
    "lever": {"label": "Company careers page", "url": "https://www.lever.co/"},
    "ashby": {"label": "Company careers page", "url": "https://www.ashbyhq.com/"},
}

INDIA_PLACES = (
    "india", "bengaluru", "bangalore", "mumbai", "navi mumbai", "delhi", "new delhi", "gurgaon",
    "gurugram", "noida", "hyderabad", "pune", "chennai", "kolkata", "ahmedabad", "jaipur", "kochi",
    "coimbatore", "chandigarh", "indore", "mahape", "thane", "trivandrum", "thiruvananthapuram",
    "mysore", "mysuru", "bhubaneswar", "lucknow", "nagpur", "vadodara", "surat", "goa",
)
_INDIA_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in INDIA_PLACES) + r")\b", re.I)
SUMMARY_CHARS = 400


class SourceError(Exception):
    """A user-safe reason a feed could not be read (never contains a key)."""


@dataclass
class ListingItem:
    source: str
    feed: str
    source_job_id: str
    title: str
    company: str
    url: str
    location: str | None = None
    is_remote: bool = False
    summary: str | None = None
    category: str | None = None
    employment_type: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    posted_at: datetime | None = None

    @property
    def dedupe_key(self) -> str:
        city = (self.location or "").split(",")[0]
        parts = [_norm(self.title), _norm(self.company), _norm(city)]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()


# ----------------------------------------------------------------- helpers

def _norm(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).split())


def _str(value: Any, limit: int) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        value = str(value)
    if not isinstance(value, str):
        return None
    value = " ".join(html.unescape(value).split())
    return value[:limit] or None


def _plain(value: Any, limit: int) -> str | None:
    """Plain-text, length-capped version of an HTML or text field."""
    raw = value if isinstance(value, str) else ""
    if not raw.strip():
        return None
    if "&lt;" in raw:  # Greenhouse sends HTML-escaped HTML
        raw = html.unescape(raw)
    if "<" in raw:
        raw, _links = html_to_text(raw)
    text = " ".join(html.unescape(raw).split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return text or None


def _web_url(value: Any) -> str | None:
    url = _str(value, 2000)
    if url and url.startswith(("https://", "http://")) and " " not in url:
        return url
    return None


def _money(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.replace(",", ""))
        except ValueError:
            return None
    if isinstance(value, int | float) and 0 < value < 2_000_000_000:
        return int(round(value))
    return None


def _when(value: Any) -> datetime | None:
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        if " " in text and "T" not in text:
            text = text.replace(" ", "T", 1)
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def is_india(location: str | None) -> bool:
    return bool(location and _INDIA_RE.search(location))


async def _get_json(fetcher: SafeFetcher, url: str, host: str) -> Any:
    try:
        page = await fetcher.get(url, allowed_hosts={host}, accept_types=JSON_TYPES)
    except FetchError as exc:
        raise SourceError(str(exc)) from None  # no URL in the message: it may hold a key
    try:
        return json.loads(page.text)
    except ValueError:
        raise SourceError("The source returned invalid data.") from None


# ----------------------------------------------------------------- Adzuna

def adzuna_url(app_id: str, app_key: str, country: str, page: int, keyword: str, max_days_old: int) -> str:
    query = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": 50,
        "sort_by": "date",
        "max_days_old": max_days_old,
        "content-type": "application/json",
    }
    if keyword:
        query["what"] = keyword
    return f"https://{ADZUNA_HOST}/v1/api/jobs/{country}/search/{page}?{urlencode(query)}"


def parse_adzuna(data: Any, country: str) -> list[ListingItem]:
    results = data.get("results") if isinstance(data, dict) else None
    out: list[ListingItem] = []
    currency = {"in": "INR", "gb": "GBP", "us": "USD"}.get(country)
    for job in results if isinstance(results, list) else []:
        if not isinstance(job, dict):
            continue
        jid = _str(job.get("id"), 100)
        title = _plain(job.get("title"), 300)  # titles can contain <strong> highlight tags
        company = job.get("company") if isinstance(job.get("company"), dict) else {}
        company_name = _str(company.get("display_name"), 300)
        url = _web_url(job.get("redirect_url"))
        if not (jid and title and company_name and url):
            continue
        loc = job.get("location") if isinstance(job.get("location"), dict) else {}
        category = job.get("category") if isinstance(job.get("category"), dict) else {}
        predicted = str(job.get("salary_is_predicted", "0")) == "1"
        smin = None if predicted else _money(job.get("salary_min"))
        smax = None if predicted else _money(job.get("salary_max"))
        location = _str(loc.get("display_name"), 300)
        summary = _plain(job.get("description"), SUMMARY_CHARS)
        out.append(ListingItem(
            source="adzuna",
            feed=f"adzuna:{country}",
            source_job_id=jid,
            title=title,
            company=company_name,
            url=url,
            location=location,
            is_remote=bool(re.search(r"\bremote\b|work from home|\bwfh\b", f"{title} {location or ''}", re.I)),
            summary=summary,
            category=_str(category.get("label"), 120),
            employment_type=_str(job.get("contract_time"), 60),
            salary_min=smin,
            salary_max=smax,
            salary_currency=currency if (smin or smax) else None,
            salary_period="yearly" if (smin or smax) else None,
            posted_at=_when(job.get("created")),
        ))
    return out


async def fetch_adzuna(
    fetcher: SafeFetcher, *, app_id: str, app_key: str, country: str, pages: int,
    keywords: list[str], max_days_old: int,
) -> list[ListingItem]:
    out: list[ListingItem] = []
    for keyword in keywords or [""]:
        for page in range(1, max(1, pages) + 1):
            data = await _get_json(
                fetcher, adzuna_url(app_id, app_key, country, page, keyword, max_days_old), ADZUNA_HOST
            )
            batch = parse_adzuna(data, country)
            out.extend(batch)
            if len(batch) < 50:
                break
    return out


# ----------------------------------------------------------------- Jobicy

def jobicy_url(geo: str) -> str:
    return f"https://{JOBICY_HOST}/api/jobs?" + urlencode({"count": 100, "geo": geo})


def _first(value: Any) -> Any:
    return value[0] if isinstance(value, list) and value else value


def parse_jobicy(data: Any, geo: str) -> list[ListingItem]:
    jobs = data.get("jobs") if isinstance(data, dict) else None
    out: list[ListingItem] = []
    for job in jobs if isinstance(jobs, list) else []:
        if not isinstance(job, dict):
            continue
        jid = _str(job.get("id"), 100)
        title = _str(job.get("jobTitle"), 300)
        company = _str(job.get("companyName"), 300)
        url = _web_url(job.get("url"))
        if not (jid and title and company and url):
            continue
        smin, smax = _money(job.get("salaryMin")), _money(job.get("salaryMax"))
        geo_name = _str(job.get("jobGeo"), 200)
        out.append(ListingItem(
            source="jobicy",
            feed=f"jobicy:{geo}",
            source_job_id=jid,
            title=title,
            company=company,
            url=url,
            location=f"Remote ({geo_name})" if geo_name else "Remote",
            is_remote=True,
            summary=_plain(job.get("jobExcerpt") or job.get("jobDescription"), SUMMARY_CHARS),
            category=_str(_first(job.get("jobIndustry")), 120),
            employment_type=_str(_first(job.get("jobType")), 60),
            salary_min=smin,
            salary_max=smax,
            salary_currency=_str(job.get("salaryCurrency"), 8) if (smin or smax) else None,
            salary_period=_str(job.get("salaryPeriod"), 20) if (smin or smax) else None,
            posted_at=_when(job.get("pubDate")),
        ))
    return out


async def fetch_jobicy(fetcher: SafeFetcher, geo: str) -> list[ListingItem]:
    return parse_jobicy(await _get_json(fetcher, jobicy_url(geo), JOBICY_HOST), geo)


# ----------------------------------------------------------------- company boards

def parse_board_spec(spec: str) -> list[tuple[DiscoveryProvider, str, str]]:
    """'lever:acme=Acme Corp, greenhouse:foo' -> [(provider, token, company name)].

    The name after '=' is how the company is shown; without it the board name is
    title-cased. Bad entries are skipped.
    """
    out = []
    for part in (spec or "").split(","):
        entry, _, label = part.partition("=")
        provider, _, token = entry.strip().partition(":")
        try:
            prov = DiscoveryProvider(provider.strip().lower())
        except ValueError:
            continue
        token = token.strip().lower()
        if token:
            name = " ".join(label.split()) or token.replace("-", " ").replace("_", " ").title()
            out.append((prov, token, name[:300]))
    return out


async def fetch_company_board(
    fetcher: SafeFetcher, provider: DiscoveryProvider, token: str, company: str | None = None,
) -> list[ListingItem]:
    try:
        postings = await fetch_board(provider, token, fetcher)
    except DiscoveryError as exc:
        raise SourceError(str(exc)) from None
    out: list[ListingItem] = []
    name = company or token.title()
    for p in postings:
        url = p.listing_url or p.apply_url
        if not url or not is_india(p.location):
            continue
        out.append(ListingItem(
            source=provider.value,
            feed=f"{provider.value}:{token}",
            source_job_id=f"{token}:{p.source_job_id}"[:200],
            title=p.title,
            company=name,
            url=url,
            location=p.location,
            is_remote=bool(p.remote) or bool(re.search(r"\bremote\b", p.location or "", re.I)),
            summary=_plain(p.description, SUMMARY_CHARS),
            posted_at=p.posted_at,
        ))
    return out
