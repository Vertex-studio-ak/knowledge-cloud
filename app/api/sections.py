"""Section CRUD. Dashboard uses cookie auth; agents may also create via API key."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import API_PREFIX
from ..core.deps import Principal, current_principal, current_user, user_scope
from ..db.models import Chunk, File, Section, User
from ..db.session import TenantScope, get_session

router = APIRouter(prefix=f"{API_PREFIX}/sections", tags=["sections"])


class SectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(pattern="^(instruction|memory)$")
    description: Optional[str] = Field(default=None, max_length=2000)


class SectionPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)


def serialize(section: Section, file_count: int = 0, bytes_used: int = 0,
              ready: int = 0, pending: int = 0, failed: int = 0) -> dict:
    return {
        "id": section.id,
        "name": section.name,
        "type": section.type,
        "description": section.description,
        "file_count": file_count,
        "bytes_used": bytes_used,
        "files_ready": ready,
        "files_pending": pending,
        "files_failed": failed,
        "created_at": section.created_at.isoformat() if section.created_at else None,
        "updated_at": section.updated_at.isoformat() if section.updated_at else None,
    }


def _with_stats(db: Session, user_id: str) -> List[dict]:
    """Two flat queries, no N+1: one for sections, one for per-status counts.

    Status counts are aggregated with FILTER (WHERE ...), which Postgres supports
    natively — cleaner and faster than a CASE sum, and avoids the untyped-cast
    trap that a naive boolean sum falls into.
    """
    rows = db.execute(
        select(
            Section,
            func.count(File.id).label("files"),
            func.coalesce(func.sum(File.size_bytes), 0).label("bytes"),
            func.count(File.id).filter(File.status == "ready").label("ready"),
            func.count(File.id).filter(File.status.in_(("queued", "processing"))).label("pending"),
            func.count(File.id).filter(File.status == "error").label("failed"),
        )
        .outerjoin(File, File.section_id == Section.id)
        .where(Section.user_id == user_id)
        .group_by(Section.id)
        .order_by(Section.created_at)
    ).all()

    return [
        serialize(
            section, int(files or 0), int(total or 0),
            ready=int(ready or 0), pending=int(pending or 0), failed=int(failed or 0),
        )
        for section, files, total, ready, pending, failed in rows
    ]


@router.get("")
def list_sections(user: User = Depends(current_user), db: Session = Depends(get_session)):
    return {"sections": _with_stats(db, user.id)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_section(payload: SectionIn, scope: TenantScope = Depends(user_scope)):
    section = Section(name=payload.name.strip(), type=payload.type, description=payload.description)
    scope.add(section)
    try:
        scope.commit()
    except IntegrityError:
        scope.db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A section with this name already exists")
    return serialize(section)


@router.get("/{section_id}")
def get_section(section_id: str, scope: TenantScope = Depends(user_scope)):
    section = scope.get_or_none(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
    files = scope.all(File, File.section_id == section_id, order_by=File.created_at.desc())
    by_status: dict[str, int] = {}
    for f in files:
        by_status[f.status] = by_status.get(f.status, 0) + 1
    data = serialize(
        section, len(files), sum(f.size_bytes or 0 for f in files),
        ready=by_status.get("ready", 0),
        pending=by_status.get("queued", 0) + by_status.get("processing", 0),
        failed=by_status.get("error", 0),
    )
    data["files"] = [
        {
            "id": f.id, "filename": f.filename, "size_bytes": f.size_bytes,
            "status": f.status, "error_message": f.error_message,
            "chunk_count": f.chunk_count, "source": f.source,
            "created_at": f.created_at.isoformat() if f.created_at else None,
            "preview": (f.raw_text or "")[:280],
        }
        for f in files
    ]
    return data


@router.patch("/{section_id}")
def rename_section(section_id: str, payload: SectionPatch, scope: TenantScope = Depends(user_scope)):
    section = scope.get_or_none(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
    if payload.name is not None:
        section.name = payload.name.strip()
    if payload.description is not None:
        section.description = payload.description
    try:
        scope.commit()
    except IntegrityError:
        scope.db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A section with this name already exists")
    return serialize(section)


@router.delete("/{section_id}")
def delete_section(section_id: str, scope: TenantScope = Depends(user_scope)):
    section = scope.get_or_none(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")

    freed = int(scope.db.execute(
        select(func.coalesce(func.sum(File.size_bytes), 0)).where(File.section_id == section_id)
    ).scalar() or 0)

    scope.delete(section)          # cascades to files + chunks
    user = scope.user()
    if user:                       # keep the quota counter honest
        user.storage_used_bytes = max(0, (user.storage_used_bytes or 0) - freed)
    scope.commit()
    return {"deleted": section_id, "freed_bytes": freed}
