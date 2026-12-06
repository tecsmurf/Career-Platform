"""
Job listings — a shared, public feed of fresh openings, refreshed daily.

    job_listings           one row per posting, from an official API or a public company job board
    listing_refresh_runs   one row per refresh (what each source returned, what was added/removed)

Unlike everything else in the app these rows are NOT owned by a user: every
visitor sees the same feed. A user copies a listing into their own tracker
with "Save", which creates a normal `jobs` row.

Both are new tables, so `create_all` creates them on the next start.
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class JobListing(Base):
    __tablename__ = "job_listings"
    __table_args__ = (
        UniqueConstraint("source", "source_job_id", name="uq_job_listings_source_job"),
        Index("ix_job_listings_posted", "posted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # adzuna | jobicy | greenhouse | lever | ashby
    source: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    # Which feed returned it, e.g. "adzuna:in", "jobicy:apac", "lever:weekdayworks".
    feed: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_job_id: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    company: Mapped[str] = mapped_column(String(300), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # The original posting. Visitors always apply there, never here.
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # plain text, short
    category: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    employment_type: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    # Only salaries the source states. Estimated/predicted salaries are dropped.
    salary_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    salary_period: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # sha256 of normalised title|company|city: the same opening from two sources is shown once.
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class ListingRefreshRun(Base):
    __tablename__ = "listing_refresh_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # schedule | cron | stale (a visitor found the feed out of date) | manual
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)
    # running | ok | partial (some sources failed) | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Per feed: {"adzuna:in": {"ok": true, "fetched": 250, "added": 40, ...}, ...}
    summary_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
