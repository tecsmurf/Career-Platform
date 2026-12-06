"""Job listings: source parsing, the daily refresh (dedupe / expiry / failures) and the API."""
import json
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select, update

from app.core.config import settings
from app.core.timeutil import utcnow
from app.models.listings import JobListing, ListingRefreshRun
from app.models.models import Job
from app.services.apply.discovery import DiscoveryProvider
from app.services.apply.fetcher import FetchError
from app.services.listings import refresh as refresher
from app.services.listings import sources as src
from tests.conftest import test_session


def _iso(delta_days: float = 0) -> str:
    return (utcnow() - timedelta(days=delta_days)).isoformat()


def adzuna_payload(n: int = 3, start: int = 0) -> dict:
    results = []
    for i in range(start, start + n):
        results.append({
            "id": str(4000 + i),
            "title": f"<strong>Python</strong> Developer {i}",
            "company": {"display_name": f"Acme {i}"},
            "location": {"display_name": "Bengaluru, Karnataka"},
            "redirect_url": f"https://www.adzuna.in/land/ad/{4000 + i}?se=x",
            "created": _iso(1),
            "description": "Build APIs with <b>FastAPI</b> and PostgreSQL.",
            "salary_min": 900000,
            "salary_max": 1500000,
            "salary_is_predicted": "0",
            "contract_time": "full_time",
            "category": {"label": "IT Jobs", "tag": "it-jobs"},
        })
    return {"count": n, "results": results}


def jobicy_payload() -> dict:
    return {"jobs": [{
        "id": 101,
        "url": "https://jobicy.com/jobs/101-react-engineer",
        "jobTitle": "React Engineer",
        "companyName": "Remote Co",
        "jobIndustry": ["Engineering"],
        "jobType": ["full-time"],
        "jobGeo": "APAC",
        "jobExcerpt": "Ship UI &amp; features.",
        "pubDate": "2026-12-05 10:00:00",
        "salaryMin": 40000, "salaryMax": 60000, "salaryCurrency": "USD", "salaryPeriod": "yearly",
    }]}


def lever_payload(ids=("a1", "a2", "a3")) -> list:
    places = {"a1": "Bengaluru", "a2": "San Francisco", "a3": "Remote - India"}
    return [{
        "id": i,
        "text": f"Engineer {i}",
        "categories": {"location": places.get(i, "Pune")},
        "hostedUrl": f"https://jobs.lever.co/acme/{i}",
        "applyUrl": f"https://jobs.lever.co/acme/{i}/apply",
        "descriptionPlain": "Join us.",
        "createdAt": int((utcnow() - timedelta(days=2)).timestamp() * 1000),
    } for i in ids]


class FakeFetcher:
    """Routes by host; a value that is an Exception is raised."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.urls: list[str] = []

    async def get(self, url, *, allowed_hosts=None, accept_types=None):
        self.urls.append(url)
        parts = urlsplit(url)
        assert allowed_hosts and parts.hostname in allowed_hosts
        key = parts.hostname
        if key == "api.adzuna.com":
            key = f"adzuna:{parts.path.rsplit('/', 1)[-1]}"
        value = self.routes.get(key)
        if value is None:
            raise FetchError("The site answered with HTTP 404.")
        if isinstance(value, Exception):
            raise value
        return SimpleNamespace(text=json.dumps(value))


@pytest.fixture
def sources_on(monkeypatch):
    monkeypatch.setattr(settings, "ADZUNA_APP_ID", "id123")
    monkeypatch.setattr(settings, "ADZUNA_APP_KEY", "secretkey456")
    monkeypatch.setattr(settings, "ADZUNA_PAGES", 2)
    monkeypatch.setattr(settings, "JOBICY_ENABLED", True)
    monkeypatch.setattr(settings, "JOBICY_GEOS", "apac")
    monkeypatch.setattr(settings, "LISTINGS_BOARDS", "lever:acme=Acme Labs")


async def _run(fetcher, force=True):
    return await refresher.refresh_listings(test_session, trigger="manual", force=force, fetcher=fetcher)


async def _count(**where) -> int:
    async with test_session() as db:
        q = select(func.count()).select_from(JobListing)
        for k, v in where.items():
            q = q.where(getattr(JobListing, k) == v)
        return (await db.execute(q)).scalar_one()


# ----------------------------------------------------------------- parsing

def test_parse_adzuna_strips_tags_and_keeps_stated_salary():
    items = src.parse_adzuna(adzuna_payload(1), "in")
    assert len(items) == 1
    item = items[0]
    assert item.title == "Python Developer 0"
    assert item.company == "Acme 0"
    assert item.salary_currency == "INR" and item.salary_min == 900000
    assert item.summary == "Build APIs with FastAPI and PostgreSQL."
    assert item.url.startswith("https://www.adzuna.in/")


def test_parse_adzuna_drops_predicted_salary_and_bad_rows():
    data = adzuna_payload(2)
    data["results"][0]["salary_is_predicted"] = "1"
    data["results"][1]["redirect_url"] = "javascript:alert(1)"
    items = src.parse_adzuna(data, "in")
    assert len(items) == 1
    assert items[0].salary_min is None and items[0].salary_currency is None


def test_parse_jobicy():
    [item] = src.parse_jobicy(jobicy_payload(), "apac")
    assert item.is_remote and item.location == "Remote (APAC)"
    assert item.summary == "Ship UI & features."
    assert item.salary_currency == "USD" and item.category == "Engineering"
    assert item.posted_at is not None


def test_board_spec_and_india_filter():
    specs = src.parse_board_spec("lever:acme=Acme Labs, bogus:x, greenhouse:foo-bar ,")
    assert specs == [(DiscoveryProvider.LEVER, "acme", "Acme Labs"),
                     (DiscoveryProvider.GREENHOUSE, "foo-bar", "Foo Bar")]
    assert src.is_india("Remote - India") and src.is_india("Gurugram, Haryana")
    assert not src.is_india("San Francisco") and not src.is_india(None)


def test_adzuna_url_has_india_and_date_sort():
    url = src.adzuna_url("id", "key", "in", 2, "data analyst", 7)
    parts = urlsplit(url)
    assert parts.path == "/v1/api/jobs/in/search/2"
    q = parse_qs(parts.query)
    assert q["what"] == ["data analyst"] and q["sort_by"] == ["date"] and q["results_per_page"] == ["50"]


# ----------------------------------------------------------------- refresh

@pytest.mark.asyncio
async def test_refresh_imports_all_sources_and_keeps_only_india_board_jobs(sources_on):
    fetcher = FakeFetcher({
        "adzuna:1": adzuna_payload(3),
        "jobicy.com": jobicy_payload(),
        "api.lever.co": lever_payload(),
    })
    outcome = await _run(fetcher)
    assert outcome.status == "ok"
    assert await _count(source="adzuna") == 3
    assert await _count(source="jobicy") == 1
    assert await _count(source="lever") == 2  # San Francisco dropped
    # Fewer than 50 results: page 2 is not requested.
    assert not any("/search/2" in u for u in fetcher.urls)
    async with test_session() as db:
        run = (await db.execute(select(ListingRefreshRun))).scalar_one()
        assert run.status == "ok" and run.added == 6
        assert "secretkey456" not in (run.summary_json or "")
        lever = (await db.execute(select(JobListing).where(JobListing.source == "lever"))).scalars().first()
        assert lever.company == "Acme Labs"


@pytest.mark.asyncio
async def test_second_run_updates_instead_of_duplicating(sources_on):
    routes = {"adzuna:1": adzuna_payload(3), "jobicy.com": jobicy_payload(), "api.lever.co": lever_payload()}
    await _run(FakeFetcher(routes))
    outcome = await _run(FakeFetcher(routes))
    assert outcome.added == 0 and outcome.updated == 6
    assert await _count() == 6


@pytest.mark.asyncio
async def test_same_opening_from_two_sources_is_shown_once(sources_on):
    board = lever_payload(("a1",))
    board[0]["text"] = "Python Developer 0"
    adz = adzuna_payload(1)
    adz["results"][0]["company"]["display_name"] = "Acme Labs"
    outcome = await _run(FakeFetcher({"adzuna:1": adz, "api.lever.co": board}))
    assert await _count() == 1
    assert sum(r.duplicates for r in outcome.feeds.values()) == 1


@pytest.mark.asyncio
async def test_closed_board_postings_are_removed(sources_on):
    await _run(FakeFetcher({"api.lever.co": lever_payload(("a1", "a3"))}))
    assert await _count(source="lever") == 2
    outcome = await _run(FakeFetcher({"api.lever.co": lever_payload(("a1",))}))
    assert await _count(source="lever") == 1
    assert outcome.feeds["lever:acme"].removed == 1


@pytest.mark.asyncio
async def test_failed_feed_keeps_its_listings_and_marks_run_partial(sources_on):
    await _run(FakeFetcher({"adzuna:1": adzuna_payload(2), "jobicy.com": jobicy_payload(),
                            "api.lever.co": lever_payload()}))
    outcome = await _run(FakeFetcher({"adzuna:1": FetchError("The site answered with HTTP 500."),
                                      "jobicy.com": jobicy_payload(), "api.lever.co": lever_payload()}))
    assert outcome.status == "partial"
    assert not outcome.feeds["adzuna:in"].ok and "HTTP 500" in outcome.feeds["adzuna:in"].error
    assert await _count(source="adzuna") == 2


@pytest.mark.asyncio
async def test_all_feeds_failing_marks_run_failed(sources_on):
    outcome = await _run(FakeFetcher({}))
    assert outcome.status == "failed"
    async with test_session() as db:
        assert await refresher.last_finished_run(db) is None


@pytest.mark.asyncio
async def test_old_listings_expire_and_total_is_capped(sources_on, monkeypatch):
    await _run(FakeFetcher({"adzuna:1": adzuna_payload(5)}))
    async with test_session() as db:
        await db.execute(update(JobListing).where(JobListing.source_job_id == "4000")
                         .values(posted_at=utcnow() - timedelta(days=45)))
        await db.commit()
    monkeypatch.setattr(settings, "LISTINGS_MAX_TOTAL", 100)
    outcome = await _run(FakeFetcher({}))
    assert outcome.removed == 1
    assert await _count() == 4


@pytest.mark.asyncio
async def test_adzuna_off_without_key_and_pages_stop_on_short_page(sources_on, monkeypatch):
    fetcher = FakeFetcher({"adzuna:1": adzuna_payload(50), "adzuna:2": adzuna_payload(10, start=50)})
    await _run(fetcher)
    assert await _count(source="adzuna") == 60
    monkeypatch.setattr(settings, "ADZUNA_APP_KEY", "")
    fetcher = FakeFetcher({})
    await _run(fetcher)
    assert not any("adzuna" in u for u in fetcher.urls)


@pytest.mark.asyncio
async def test_not_due_until_refresh_hours_pass(sources_on):
    async with test_session() as db:
        assert await refresher.is_due(db)
    await _run(FakeFetcher({"jobicy.com": jobicy_payload()}))
    async with test_session() as db:
        assert not await refresher.is_due(db)
    assert await _run(FakeFetcher({}), force=False) is None
    async with test_session() as db:
        await db.execute(update(ListingRefreshRun).values(finished_at=utcnow() - timedelta(hours=25)))
        await db.commit()
        assert await refresher.is_due(db)


# ----------------------------------------------------------------- API

@pytest.mark.asyncio
async def test_listings_are_public_and_searchable(client, sources_on):
    await _run(FakeFetcher({"adzuna:1": adzuna_payload(3), "jobicy.com": jobicy_payload(),
                            "api.lever.co": lever_payload()}))
    res = await client.get("/api/listings")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 6 and body["last_refreshed_at"]
    first = body["items"][0]
    assert {"url", "source_label", "source_url", "is_new"} <= first.keys()

    res = await client.get("/api/listings", params={"q": "react"})
    assert [i["title"] for i in res.json()["items"]] == ["React Engineer"]
    res = await client.get("/api/listings", params={"remote": "true"})
    assert {i["source"] for i in res.json()["items"]} >= {"jobicy"}
    res = await client.get("/api/listings", params={"location": "bengaluru"})
    assert res.json()["total"] == 4
    res = await client.get("/api/listings", params={"q": "100%_"})
    assert res.json()["total"] == 0
    res = await client.get("/api/listings", params={"source": "adzuna", "page_size": 2})
    assert res.json()["total"] == 3 and len(res.json()["items"]) == 2

    status_res = await client.get("/api/listings/status")
    assert status_res.json()["by_source"] == {"adzuna": 3, "jobicy": 1, "lever": 2}


@pytest.mark.asyncio
async def test_save_listing_to_tracker(client, auth_client, sources_on):
    await _run(FakeFetcher({"adzuna:1": adzuna_payload(1)}))
    listing_id = (await auth_client.get("/api/listings")).json()["items"][0]["id"]

    res = await auth_client.post(f"/api/listings/{listing_id}/save")
    assert res.status_code == 201 and res.json()["already_saved"] is False
    job = (await auth_client.get(f"/api/jobs/{res.json()['job_id']}")).json()
    assert job["status"] == "saved" and job["company"] == "Acme 0"
    assert job["job_url"].startswith("https://www.adzuna.in/") and job["salary_min"] == 900000

    again = await auth_client.post(f"/api/listings/{listing_id}/save")
    assert again.json() == {"job_id": job["id"], "already_saved": True}
    async with test_session() as db:
        assert (await db.execute(select(func.count()).select_from(Job))).scalar_one() == 1

    missing = await auth_client.post("/api/listings/999999/save")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_save_requires_sign_in(client, sources_on):
    await _run(FakeFetcher({"adzuna:1": adzuna_payload(1)}))
    listing_id = (await client.get("/api/listings")).json()["items"][0]["id"]
    assert (await client.post(f"/api/listings/{listing_id}/save")).status_code == 401


@pytest.mark.asyncio
async def test_cron_refresh_endpoint_needs_the_token(client, monkeypatch):
    assert (await client.post("/api/listings/refresh")).status_code == 404  # no token configured
    monkeypatch.setattr(settings, "LISTINGS_CRON_TOKEN", "s3cret-token")
    assert (await client.post("/api/listings/refresh")).status_code == 403
    assert (await client.post("/api/listings/refresh", headers={"X-Listings-Token": "nope"})).status_code == 403

    started = {}

    def fake_start(factory, *, trigger, force=False):
        started.update(trigger=trigger, force=force)
        return True

    monkeypatch.setattr(refresher, "start_background_refresh", fake_start)
    res = await client.post("/api/listings/refresh", headers={"X-Listings-Token": "s3cret-token"})
    assert res.status_code == 202 and res.json()["started"] is True
    assert started == {"trigger": "cron", "force": True}


@pytest.mark.asyncio
async def test_stale_feed_starts_a_background_refresh_for_visitors(client, monkeypatch):
    monkeypatch.setattr(settings, "LISTINGS_SCHEDULER_ENABLED", True)
    calls = []
    monkeypatch.setattr(refresher, "start_background_refresh",
                        lambda factory, *, trigger, force=False: calls.append(trigger) or True)
    res = await client.get("/api/listings")
    assert res.json()["refreshing"] is True and calls == ["stale"]


@pytest.mark.asyncio
async def test_listings_kill_switch(client, monkeypatch):
    monkeypatch.setattr(settings, "LISTINGS_ENABLED", False)
    assert (await client.get("/api/listings")).status_code == 503
