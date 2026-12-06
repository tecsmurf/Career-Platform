"""
Job listings endpoints — /api/listings/*
=========================================

    GET  /listings                 public: search fresh openings (no sign-in needed)
    GET  /listings/status          public: when the feed was last refreshed, per-source counts
    POST /listings/{id}/save       signed in: copy a listing into your tracker as "saved"
    POST /listings/refresh         cron only (X-Listings-Token): start a refresh now

Visitors always apply on the original posting; every listing carries its
source so the UI can credit it.
"""
from __future__ import annotations

import hmac
import json
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.auth import get_current_user
from app.core.config import settings
from app.core.timeutil import as_utc, iso, utcnow
from app.database import async_session, get_db
from app.models.listings import JobListing, ListingRefreshRun
from app.models.models import Job
from app.services.listings import refresh as refresher
from app.services.listings.sources import SOURCE_INFO

router = APIRouter()

NEW_WITHIN = timedelta(hours=36)


def listings_session_factory() -> async_sessionmaker:
    """Session factory for background refreshes (overridden in tests)."""
    return async_session


def _require_enabled() -> None:
    if not settings.LISTINGS_ENABLED:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Job listings are turned off.")


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _listing_out(row: JobListing, now) -> dict:
    info = SOURCE_INFO.get(row.source, {"label": row.source, "url": ""})
    first_seen = row.first_seen_at
    return {
        "id": row.id,
        "title": row.title,
        "company": row.company,
        "location": row.location,
        "is_remote": row.is_remote,
        "url": row.url,
        "summary": row.summary,
        "category": row.category,
        "employment_type": row.employment_type,
        "salary_min": row.salary_min,
        "salary_max": row.salary_max,
        "salary_currency": row.salary_currency,
        "salary_period": row.salary_period,
        "posted_at": iso(row.posted_at),
        "first_seen_at": iso(first_seen),
        "is_new": bool(first_seen and now - as_utc(first_seen) <= NEW_WITHIN),
        "source": row.source,
        "source_label": info["label"],
        "source_url": info["url"],
    }


@router.get("")
async def list_listings(
    q: str | None = Query(None, max_length=100, description="Words in the title or company"),
    location: str | None = Query(None, max_length=100),
    remote: bool | None = None,
    source: Literal["adzuna", "jobicy", "greenhouse", "lever", "ashby"] | None = None,
    sort: Literal["newest", "posted"] = "newest",
    page: int = Query(1, ge=1, le=200),
    page_size: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    factory: async_sessionmaker = Depends(listings_session_factory),
):
    _require_enabled()
    filters = []
    for word in (q or "").split()[:6]:
        pattern = _like(word)
        filters.append(or_(JobListing.title.ilike(pattern, escape="\\"),
                           JobListing.company.ilike(pattern, escape="\\")))
    if location and location.strip():
        filters.append(JobListing.location.ilike(_like(location.strip()), escape="\\"))
    if remote is not None:
        filters.append(JobListing.is_remote.is_(remote))
    if source:
        filters.append(JobListing.source == source)
    where = and_(*filters) if filters else true()

    total = (await db.execute(select(func.count()).select_from(JobListing).where(where))).scalar_one()
    when = func.coalesce(JobListing.posted_at, JobListing.first_seen_at)
    order = (JobListing.first_seen_at.desc(), when.desc(), JobListing.id.desc()) if sort == "newest" \
        else (when.desc(), JobListing.id.desc())
    rows = (await db.execute(
        select(JobListing).where(where).order_by(*order)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    # Render's free plan sleeps, so the in-process schedule can miss a day:
    # a visitor who finds the feed out of date starts a refresh in the background.
    refreshing = False
    if settings.LISTINGS_SCHEDULER_ENABLED and await refresher.is_due(db):
        refreshing = refresher.start_background_refresh(factory, trigger="stale")

    last = await refresher.last_finished_run(db)
    now = utcnow()
    return {
        "items": [_listing_out(r, now) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "last_refreshed_at": iso(last.finished_at) if last else None,
        "refreshing": refreshing,
    }


@router.get("/status")
async def listings_status(db: AsyncSession = Depends(get_db)):
    _require_enabled()
    counts = dict((await db.execute(
        select(JobListing.source, func.count()).group_by(JobListing.source)
    )).all())
    last = await refresher.last_finished_run(db)
    feeds = {}
    if last and last.summary_json:
        try:
            feeds = {k: {"ok": v.get("ok"), "fetched": v.get("fetched", 0)} for k, v in json.loads(last.summary_json).items()}
        except (ValueError, AttributeError):
            feeds = {}
    return {
        "total": sum(counts.values()),
        "by_source": counts,
        "sources": [
            {"key": key, "label": info["label"], "url": info["url"], "count": counts.get(key, 0)}
            for key, info in SOURCE_INFO.items()
        ],
        "adzuna_configured": settings.adzuna_active,
        "last_refreshed_at": iso(last.finished_at) if last else None,
        "last_status": last.status if last else None,
        "feeds": feeds,
        "refresh_hours": settings.LISTINGS_REFRESH_HOURS,
    }


@router.post("/refresh", status_code=status.HTTP_202_ACCEPTED)
async def trigger_refresh(
    x_listings_token: str | None = Header(None),
    factory: async_sessionmaker = Depends(listings_session_factory),
):
    expected = settings.LISTINGS_CRON_TOKEN.strip()
    if not expected:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not x_listings_token or not hmac.compare_digest(x_listings_token.encode(), expected.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid token")
    _require_enabled()
    # Forced: the daily cron is the schedule, even if a visitor refreshed a few hours ago.
    started = refresher.start_background_refresh(factory, trigger="cron", force=True)
    return {"started": started, "detail": "Refresh started." if started else "A refresh is already running."}


@router.post("/{listing_id}/save", status_code=status.HTTP_201_CREATED)
async def save_listing(listing_id: int, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _require_enabled()
    listing = await db.get(JobListing, listing_id)
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That listing has closed or was removed.")
    url = listing.url if len(listing.url) <= 500 else None
    if url:
        existing = (await db.execute(
            select(Job).where(Job.user_id == user.id, Job.job_url == url).limit(1)
        )).scalar_one_or_none()
        if existing is not None:
            return {"job_id": existing.id, "already_saved": True}
    label = SOURCE_INFO.get(listing.source, {}).get("label", listing.source)
    notes = f"Saved from CareerPlatform job listings (source: {label})."
    if not url:
        notes += f"\nOriginal posting: {listing.url}"
    salary_inr = listing.salary_currency == "INR" and listing.salary_period == "yearly"
    job = Job(
        user_id=user.id,
        company=listing.company[:255],
        position=listing.title[:255],
        status="saved",
        job_url=url,
        location=(listing.location or None) and listing.location[:255],
        salary_min=listing.salary_min if salary_inr else None,
        salary_max=listing.salary_max if salary_inr else None,
        notes=notes,
    )
    db.add(job)
    await db.flush()
    return {"job_id": job.id, "already_saved": False}
