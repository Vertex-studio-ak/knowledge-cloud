"""The agent-facing contract (§2.4).

Authenticated with `Authorization: Bearer <api-key>`. These endpoints are plain
REST — a developer can curl them without knowing anything about AI — while the
MCP server and the published tool schemas call the exact same service functions.
"""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import API_PREFIX, DEFAULT_TOP_K, MAX_TOP_K
from ..core.deps import Principal, current_principal
from ..db.models import RequestLog
from ..db.session import get_session
from ..services.retrieval import (
    AccessDenied, SectionNotFound, get_instructions, search_memory,
)

router = APIRouter(prefix=API_PREFIX, tags=["agent-api"])


class MemorySearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=4000,
                       description="Natural-language question to search the memory for")
    section_id: Optional[str] = Field(default=None, description="Restrict to one Memory section")
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=MAX_TOP_K)
    min_score: float = Field(default=0.0, ge=-1.0, le=1.0,
                             description="Drop results below this cosine similarity")


def log_request(
    db: Session, principal: Principal, endpoint: str, *, method: str = "POST",
    section_id: Optional[str] = None, query_text: Optional[str] = None,
    top_k: Optional[int] = None, result_count: Optional[int] = None,
    top_score: Optional[float] = None, latency_ms: Optional[int] = None,
    status_code: int = 200, transport: str = "rest",
) -> None:
    """Best-effort analytics logging — never breaks the caller's request."""
    try:
        db.add(RequestLog(
            user_id=principal.user_id,
            api_key_id=principal.api_key.id if principal.api_key else None,
            endpoint=endpoint, method=method, section_id=section_id,
            query_text=query_text, top_k=top_k, result_count=result_count,
            top_score=top_score, latency_ms=latency_ms, status_code=status_code,
            transport=transport,
        ))
        db.commit()
    except Exception:
        db.rollback()


@router.get("/instructions")
def read_instructions(
    section_id: Optional[str] = Query(default=None),
    merged: bool = Query(default=False, description="Also return one concatenated string"),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_session),
):
    """Return Instruction sections in full. Agents call this on every request."""
    started = time.perf_counter()
    try:
        data = get_instructions(
            db, principal.user_id, scoped_ids=principal.scoped_section_ids,
            section_id=section_id, merged=merged,
        )
    except SectionNotFound as exc:
        log_request(db, principal, "/instructions", method="GET", status_code=404)
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except AccessDenied as exc:
        log_request(db, principal, "/instructions", method="GET", status_code=403)
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    log_request(
        db, principal, "/instructions", method="GET", section_id=section_id,
        result_count=data["total_sections"],
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    return data


@router.post("/memory/search")
def memory_search(
    payload: MemorySearchIn,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_session),
):
    """Semantic search over Memory sections; returns only relevant fragments."""
    started = time.perf_counter()
    try:
        data = search_memory(
            db, principal.user_id, payload.query, section_id=payload.section_id,
            top_k=payload.top_k, scoped_ids=principal.scoped_section_ids,
            min_score=payload.min_score,
        )
    except SectionNotFound as exc:
        log_request(db, principal, "/memory/search", query_text=payload.query, status_code=404)
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except AccessDenied as exc:
        log_request(db, principal, "/memory/search", query_text=payload.query, status_code=403)
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))
    except ValueError as exc:
        log_request(db, principal, "/memory/search", query_text=payload.query, status_code=400)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    log_request(
        db, principal, "/memory/search", section_id=payload.section_id,
        query_text=payload.query, top_k=payload.top_k,
        result_count=data["result_count"], top_score=data["top_score"],
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    return data


@router.get("/context")
def full_context(
    query: str = Query(..., min_length=1, description="What the agent needs to know"),
    top_k: int = Query(default=DEFAULT_TOP_K, ge=1, le=MAX_TOP_K),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_session),
):
    """Convenience: instructions + relevant memory in one round trip.

    Exists because the common agent pattern is 'give me my rules and the facts
    relevant to this turn', and doing that in two calls doubles latency.
    """
    started = time.perf_counter()
    instructions = get_instructions(
        db, principal.user_id, scoped_ids=principal.scoped_section_ids, merged=True
    )
    memory = search_memory(
        db, principal.user_id, query, top_k=top_k,
        scoped_ids=principal.scoped_section_ids,
    )
    log_request(
        db, principal, "/context", method="GET", query_text=query, top_k=top_k,
        result_count=memory["result_count"], top_score=memory["top_score"],
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    return {
        "instructions": instructions.get("merged_content", ""),
        "instruction_sections": instructions["sections"],
        "memory": memory["results"],
        "query": query,
    }


@router.get("/agent/sections")
def list_sections_for_agent(
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_session),
):
    """Lets an agent discover what it can search, honouring key scope."""
    from sqlalchemy import select
    from ..db.models import Section

    rows = db.execute(
        select(Section).where(Section.user_id == principal.user_id).order_by(Section.created_at)
    ).scalars().all()
    scoped = principal.scoped_section_ids
    visible = [s for s in rows if not scoped or s.id in scoped]
    log_request(db, principal, "/agent/sections", method="GET", result_count=len(visible))
    return {
        "sections": [
            {"id": s.id, "name": s.name, "type": s.type, "description": s.description}
            for s in visible
        ]
    }
