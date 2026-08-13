"""Analytics (§2.3): request volume over time, storage breakdown, history, top queries."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from ..config import API_PREFIX
from ..core.deps import current_user, user_scope
from ..db.models import Chunk, File, RequestLog, Section, User
from ..db.session import TenantScope, get_session
from ..services.quota import usage_summary

router = APIRouter(prefix=f"{API_PREFIX}/analytics", tags=["analytics"])

RANGES = {"day": 1, "week": 7, "month": 30, "quarter": 90}


def _since(range_key: str) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=RANGES.get(range_key, 7))


@router.get("/usage")
def usage(
    range: str = Query(default="week", pattern="^(day|week|month|quarter)$"),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
):
    """Single dashboard payload: storage + request counts + time series."""
    since = _since(range)
    storage = usage_summary(db, user.id)

    total_requests = db.execute(
        select(func.count()).select_from(RequestLog)
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since)
    ).scalar() or 0

    # Bucket by hour for a 1-day view, by day otherwise.
    bucket = "hour" if range == "day" else "day"
    series_rows = db.execute(
        select(
            func.date_trunc(bucket, RequestLog.created_at).label("bucket"),
            func.count().label("total"),
            func.sum(cast(RequestLog.status_code >= 400, Integer)).label("errors"),
        )
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since)
        .group_by("bucket").order_by("bucket")
    ).all()

    by_endpoint = db.execute(
        select(RequestLog.endpoint, func.count(), func.avg(RequestLog.latency_ms))
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since)
        .group_by(RequestLog.endpoint).order_by(func.count().desc())
    ).all()

    by_section = db.execute(
        select(Section.name, func.count(RequestLog.id))
        .join(Section, Section.id == RequestLog.section_id)
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since)
        .group_by(Section.name).order_by(func.count(RequestLog.id).desc()).limit(10)
    ).all()

    avg_latency = db.execute(
        select(func.avg(RequestLog.latency_ms))
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since,
               RequestLog.latency_ms.isnot(None))
    ).scalar()

    # A search returning nothing is the strongest signal of a knowledge gap (§2.3).
    empty_searches = db.execute(
        select(func.count()).select_from(RequestLog)
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since,
               RequestLog.endpoint == "/memory/search", RequestLog.result_count == 0)
    ).scalar() or 0

    totals = {
        "sections": db.execute(select(func.count()).select_from(Section)
                               .where(Section.user_id == user.id)).scalar() or 0,
        "files": db.execute(select(func.count()).select_from(File)
                            .where(File.user_id == user.id)).scalar() or 0,
        "chunks": db.execute(select(func.count()).select_from(Chunk)
                             .where(Chunk.user_id == user.id)).scalar() or 0,
    }

    return {
        "range": range,
        "since": since.isoformat(),
        "storage": storage,
        "requests": {
            "total": int(total_requests),
            "avg_latency_ms": round(float(avg_latency), 1) if avg_latency else None,
            "empty_result_searches": int(empty_searches),
            "bucket": bucket,
            "series": [
                {"t": r[0].isoformat(), "total": int(r[1]), "errors": int(r[2] or 0)}
                for r in series_rows
            ],
            "by_endpoint": [
                {"endpoint": r[0], "count": int(r[1]),
                 "avg_latency_ms": round(float(r[2]), 1) if r[2] else None}
                for r in by_endpoint
            ],
            "by_section": [{"section": r[0], "count": int(r[1])} for r in by_section],
        },
        "totals": totals,
    }


@router.get("/requests")
def request_history(
    range: str = Query(default="week", pattern="^(day|week|month|quarter)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    endpoint: Optional[str] = Query(default=None),
    hide_content: bool = Query(default=False, description="Redact query text in the response"),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
):
    """Paginated log. `hide_content` supports the privacy requirement in §2.3."""
    since = _since(range)
    stmt = select(RequestLog).where(
        RequestLog.user_id == user.id, RequestLog.created_at >= since
    )
    if endpoint:
        stmt = stmt.where(RequestLog.endpoint == endpoint)

    total = db.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar() or 0

    rows = db.execute(
        stmt.order_by(RequestLog.created_at.desc()).limit(limit).offset(offset)
    ).scalars().all()

    names = {s.id: s.name for s in db.execute(
        select(Section).where(Section.user_id == user.id)
    ).scalars().all()}

    return {
        "total": int(total), "limit": limit, "offset": offset,
        "requests": [
            {
                "id": r.id,
                "endpoint": r.endpoint,
                "method": r.method,
                "transport": r.transport,
                "section": names.get(r.section_id) if r.section_id else None,
                "query": None if hide_content else r.query_text,
                "query_redacted": hide_content and bool(r.query_text),
                "result_count": r.result_count,
                "top_score": r.top_score,
                "latency_ms": r.latency_ms,
                "status_code": r.status_code,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/top-queries")
def top_queries(
    range: str = Query(default="month", pattern="^(day|week|month|quarter)$"),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_session),
):
    """Most frequent queries + those that found nothing — i.e. missing knowledge (§2.3)."""
    since = _since(range)
    normalized = func.lower(func.trim(RequestLog.query_text))

    frequent = db.execute(
        select(normalized.label("q"), func.count().label("n"),
               func.avg(RequestLog.result_count), func.avg(RequestLog.top_score))
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since,
               RequestLog.query_text.isnot(None), RequestLog.query_text != "")
        .group_by("q").order_by(func.count().desc()).limit(limit)
    ).all()

    gaps = db.execute(
        select(normalized.label("q"), func.count().label("n"), func.avg(RequestLog.top_score))
        .where(RequestLog.user_id == user.id, RequestLog.created_at >= since,
               RequestLog.query_text.isnot(None),
               RequestLog.endpoint == "/memory/search")
        .group_by("q")
        .having(func.coalesce(func.max(RequestLog.result_count), 0) == 0)
        .order_by(func.count().desc()).limit(limit)
    ).all()

    return {
        "range": range,
        "top_queries": [
            {"query": r[0], "count": int(r[1]),
             "avg_results": round(float(r[2]), 1) if r[2] is not None else None,
             "avg_score": round(float(r[3]), 3) if r[3] is not None else None}
            for r in frequent
        ],
        "knowledge_gaps": [
            {"query": r[0], "count": int(r[1]),
             "avg_score": round(float(r[2]), 3) if r[2] is not None else None}
            for r in gaps
        ],
    }
