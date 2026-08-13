"""Storage quota enforcement (§4: 1.5 GB free tier, headroom for paid plans)."""
from __future__ import annotations

from sqlalchemy import func, select

from ..config import FREE_TIER_BYTES, PLAN_LIMITS
from ..db.models import File, Section, User


class QuotaExceeded(Exception):
    def __init__(self, used: int, limit: int, incoming: int):
        self.used, self.limit, self.incoming = used, limit, incoming
        super().__init__(
            f"Storage limit reached: {used + incoming} bytes would exceed the "
            f"{limit} byte plan limit."
        )


def limit_for(user: User) -> int:
    return PLAN_LIMITS.get(user.plan, FREE_TIER_BYTES)


def check_can_store(user: User, incoming_bytes: int) -> None:
    """Called BEFORE bytes are accepted — never after, so we cannot overshoot."""
    limit = limit_for(user)
    if user.storage_used_bytes + incoming_bytes > limit:
        raise QuotaExceeded(user.storage_used_bytes, limit, incoming_bytes)


def recalculate(db, user_id: str) -> int:
    """Authoritative recount from the files table; repairs any drift."""
    total = db.execute(
        select(func.coalesce(func.sum(File.size_bytes), 0)).where(File.user_id == user_id)
    ).scalar() or 0
    user = db.get(User, user_id)
    if user:
        user.storage_used_bytes = int(total)
        db.commit()
    return int(total)


def usage_summary(db, user_id: str) -> dict:
    user = db.get(User, user_id)
    limit = limit_for(user)
    used = int(user.storage_used_bytes or 0)

    rows = db.execute(
        select(
            Section.id, Section.name, Section.type,
            func.count(File.id), func.coalesce(func.sum(File.size_bytes), 0),
        )
        .outerjoin(File, File.section_id == Section.id)
        .where(Section.user_id == user_id)
        .group_by(Section.id, Section.name, Section.type)
        .order_by(func.coalesce(func.sum(File.size_bytes), 0).desc())
    ).all()

    percent = round(used / limit * 100, 2) if limit else 0.0
    return {
        "plan": user.plan,
        "used_bytes": used,
        "limit_bytes": limit,
        "available_bytes": max(0, limit - used),
        "percent_used": percent,
        # Thresholds the UI turns into the "approaching limit" indicator (§2.3).
        "warning": percent >= 80,
        "critical": percent >= 95,
        "by_section": [
            {
                "section_id": r[0], "name": r[1], "type": r[2],
                "file_count": int(r[3] or 0), "bytes": int(r[4] or 0),
                "percent_of_used": round(int(r[4] or 0) / used * 100, 2) if used else 0.0,
            }
            for r in rows
        ],
    }
