"""
Daily refresh of the public job-listings feed.

One run reads every enabled feed, then in a single transaction:

* upserts listings by (source, source_job_id) — the same posting is never stored twice;
* skips a new listing when an identical opening (same normalised
  title + company + city) is already shown from another source;
* removes listings a company board no longer lists (boards return their
  complete list, so a missing posting has closed);
* removes listings older than LISTINGS_MAX_AGE_DAYS and trims the oldest
  past LISTINGS_MAX_TOTAL.

A feed that fails is recorded in the run summary and leaves its existing
listings untouched. Only one run happens at a time (process lock + a recent
"running" row check), and runs are throttled to LISTINGS_REFRESH_HOURS
unless forced.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.timeutil import as_utc, utcnow
from app.models.listings import JobListing, ListingRefreshRun
from app.services.apply.fetcher import SafeFetcher
from app.services.listings import sources as src
from app.services.listings.sources import ListingItem, SourceError

log = logging.getLogger("app.listings")

_lock = asyncio.Lock()
RUNNING_STALE_AFTER = timedelta(minutes=30)
FEED_TIMEOUT_SECONDS = 90
# Fields copied from a fresh fetch onto an existing row.
_UPDATABLE = (
    "title", "company", "location", "is_remote", "url", "summary", "category", "employment_type",
    "salary_min", "salary_max", "salary_currency", "salary_period", "posted_at",
)


@dataclass
class Feed:
    key: str
    fetch: Callable[[], Awaitable[list[ListingItem]]]
    complete: bool = False  # returns every open posting (company boards), so absence = closed


@dataclass
class FeedResult:
    ok: bool
    fetched: int = 0
    added: int = 0
    updated: int = 0
    duplicates: int = 0
    removed: int = 0
    error: str | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass
class RefreshOutcome:
    run_id: int | None
    status: str
    feeds: dict[str, FeedResult] = field(default_factory=dict)
    added: int = 0
    updated: int = 0
    removed: int = 0


def _split(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def configured_feeds(fetcher: SafeFetcher) -> list[Feed]:
    feeds: list[Feed] = []
    if settings.adzuna_active:
        country = settings.ADZUNA_COUNTRY.strip().lower() or "in"
        feeds.append(Feed(f"adzuna:{country}", lambda: src.fetch_adzuna(
            fetcher,
            app_id=settings.ADZUNA_APP_ID.strip(),
            app_key=settings.ADZUNA_APP_KEY.strip(),
            country=country,
            pages=min(max(settings.ADZUNA_PAGES, 1), 20),
            keywords=_split(settings.ADZUNA_KEYWORDS),
            max_days_old=max(settings.ADZUNA_MAX_DAYS_OLD, 1),
        )))
    if settings.JOBICY_ENABLED:
        for geo in _split(settings.JOBICY_GEOS):
            feeds.append(Feed(f"jobicy:{geo}", lambda geo=geo: src.fetch_jobicy(fetcher, geo)))
    for provider, token, name in src.parse_board_spec(settings.LISTINGS_BOARDS):
        feeds.append(Feed(
            f"{provider.value}:{token}",
            lambda p=provider, t=token, n=name: src.fetch_company_board(fetcher, p, t, n),
            complete=True,
        ))
    return feeds


async def last_finished_run(db: AsyncSession) -> ListingRefreshRun | None:
    return (await db.execute(
        select(ListingRefreshRun)
        .where(ListingRefreshRun.status.in_(("ok", "partial")))
        .order_by(ListingRefreshRun.finished_at.desc())
        .limit(1)
    )).scalar_one_or_none()


async def is_due(db: AsyncSession) -> bool:
    """True when no run finished within LISTINGS_REFRESH_HOURS and none is in progress."""
    now = utcnow()
    running = (await db.execute(
        select(func.count()).select_from(ListingRefreshRun).where(
            ListingRefreshRun.status == "running",
            ListingRefreshRun.started_at > now - RUNNING_STALE_AFTER,
        )
    )).scalar_one()
    if running:
        return False
    last = await last_finished_run(db)
    if last is None or last.finished_at is None:
        return True
    return as_utc(last.finished_at) <= now - timedelta(hours=max(settings.LISTINGS_REFRESH_HOURS, 1))


async def _fetch_all(feeds: list[Feed]) -> dict[str, tuple[list[ListingItem] | None, str | None]]:
    async def one(feed: Feed):
        try:
            items = await asyncio.wait_for(feed.fetch(), FEED_TIMEOUT_SECONDS)
            return feed.key, (items, None)
        except SourceError as exc:
            return feed.key, (None, str(exc)[:300])
        except asyncio.TimeoutError:
            return feed.key, (None, "Timed out.")
        except Exception:  # one broken feed must not stop the others
            log.exception("listings.feed_failed feed=%s", feed.key)
            return feed.key, (None, "Unexpected error.")

    # A few at a time: polite to the sources and light on the free instance.
    sem = asyncio.Semaphore(3)

    async def guarded(feed: Feed):
        async with sem:
            return await one(feed)

    return dict(await asyncio.gather(*(guarded(f) for f in feeds)))


async def _store(db: AsyncSession, feeds: list[Feed], fetched: dict, outcome: RefreshOutcome) -> None:
    now = utcnow()
    for feed in feeds:
        items, error = fetched[feed.key]
        if items is None:
            outcome.feeds[feed.key] = FeedResult(ok=False, error=error)
            continue
        result = FeedResult(ok=True, fetched=len(items))
        outcome.feeds[feed.key] = result
        seen_ids: set[str] = set()
        for item in items:
            if item.source_job_id in seen_ids:
                continue
            seen_ids.add(item.source_job_id)
            existing = (await db.execute(
                select(JobListing).where(
                    JobListing.source == item.source, JobListing.source_job_id == item.source_job_id
                )
            )).scalar_one_or_none()
            if existing is not None:
                for name in _UPDATABLE:
                    setattr(existing, name, getattr(item, name))
                existing.feed = item.feed
                existing.dedupe_key = item.dedupe_key
                existing.last_seen_at = now
                result.updated += 1
                continue
            twin = (await db.execute(
                select(JobListing.id).where(
                    JobListing.dedupe_key == item.dedupe_key, JobListing.source != item.source
                ).limit(1)
            )).scalar_one_or_none()
            if twin is not None:
                result.duplicates += 1
                continue
            db.add(JobListing(
                source=item.source, feed=item.feed, source_job_id=item.source_job_id,
                dedupe_key=item.dedupe_key, first_seen_at=now, last_seen_at=now,
                **{name: getattr(item, name) for name in _UPDATABLE},
            ))
            result.added += 1
        await db.flush()
        if feed.complete:
            gone = await db.execute(
                delete(JobListing).where(JobListing.feed == feed.key, JobListing.last_seen_at < now)
            )
            result.removed = gone.rowcount or 0

    # Age limit: by posting date, or by first sighting when the source gives none.
    cutoff = now - timedelta(days=max(settings.LISTINGS_MAX_AGE_DAYS, 1))
    aged = await db.execute(delete(JobListing).where(
        func.coalesce(JobListing.posted_at, JobListing.first_seen_at) < cutoff
    ))
    removed = aged.rowcount or 0
    total = (await db.execute(select(func.count()).select_from(JobListing))).scalar_one()
    overflow = total - max(settings.LISTINGS_MAX_TOTAL, 100)
    if overflow > 0:
        oldest = select(JobListing.id).order_by(
            func.coalesce(JobListing.posted_at, JobListing.first_seen_at).asc()
        ).limit(overflow)
        trimmed = await db.execute(delete(JobListing).where(JobListing.id.in_(oldest)))
        removed += trimmed.rowcount or 0

    outcome.added = sum(r.added for r in outcome.feeds.values())
    outcome.updated = sum(r.updated for r in outcome.feeds.values())
    outcome.removed = removed + sum(r.removed for r in outcome.feeds.values())


async def refresh_listings(
    session_factory: async_sessionmaker,
    *,
    trigger: str,
    force: bool = False,
    fetcher: SafeFetcher | None = None,
) -> RefreshOutcome | None:
    """Run one refresh. Returns None when skipped (already running, or not due and not forced)."""
    if not settings.LISTINGS_ENABLED or _lock.locked():
        return None
    async with _lock:
        async with session_factory() as db:
            if not force and not await is_due(db):
                return None
            run = ListingRefreshRun(trigger=trigger, status="running", started_at=utcnow())
            db.add(run)
            await db.commit()
            run_id = run.id

        fetcher = fetcher or SafeFetcher(max_bytes=8_000_000, timeout=30)
        feeds = configured_feeds(fetcher)
        outcome = RefreshOutcome(run_id=run_id, status="failed")
        try:
            fetched = await _fetch_all(feeds)
            async with session_factory() as db:
                await _store(db, feeds, fetched, outcome)
                failures = sum(1 for r in outcome.feeds.values() if not r.ok)
                if not feeds:
                    outcome.status = "ok"
                elif failures == len(feeds):
                    outcome.status = "failed"
                else:
                    outcome.status = "partial" if failures else "ok"
                run = await db.get(ListingRefreshRun, run_id)
                run.status = outcome.status
                run.finished_at = utcnow()
                run.added, run.updated, run.removed = outcome.added, outcome.updated, outcome.removed
                run.summary_json = json.dumps({k: v.as_dict() for k, v in outcome.feeds.items()})
                await db.commit()
        except Exception:
            log.exception("listings.refresh_failed run=%s", run_id)
            async with session_factory() as db:
                run = await db.get(ListingRefreshRun, run_id)
                if run is not None:
                    run.status, run.finished_at = "failed", utcnow()
                    await db.commit()
            outcome.status = "failed"
        log.info(
            "listings.refresh run=%s trigger=%s status=%s added=%s updated=%s removed=%s failed_feeds=%s",
            run_id, trigger, outcome.status, outcome.added, outcome.updated, outcome.removed,
            [k for k, v in outcome.feeds.items() if not v.ok],
        )
        return outcome


# ----------------------------------------------------------------- background

_background: set[asyncio.Task] = set()


def start_background_refresh(session_factory: async_sessionmaker, *, trigger: str, force: bool = False) -> bool:
    """Fire-and-forget refresh. Returns False if one is already running in this process."""
    if _lock.locked() or not settings.LISTINGS_ENABLED:
        return False
    task = asyncio.create_task(refresh_listings(session_factory, trigger=trigger, force=force))
    _background.add(task)
    task.add_done_callback(_background.discard)
    return True


async def scheduler_loop(session_factory: async_sessionmaker, *, first_delay: float = 60, every: float = 3600):
    """Checks hourly and refreshes once the feed is LISTINGS_REFRESH_HOURS old."""
    await asyncio.sleep(first_delay)
    while True:
        try:
            await refresh_listings(session_factory, trigger="schedule")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("listings.scheduler_error")
        await asyncio.sleep(every)
