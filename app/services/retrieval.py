"""The retrieval core.

This module is transport-agnostic on purpose (§2.4): REST, MCP, and function
calling all call these same two functions, so there is exactly one definition of
"what an agent gets back" and the contract is not an AI-only wrapper.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import select

from ..config import DEFAULT_TOP_K, MAX_TOP_K
from ..db.models import Chunk, File, Section
from .embed import embed_query


class SectionNotFound(Exception):
    pass


class AccessDenied(Exception):
    pass


def _allowed(section_id: str, scoped_ids: Optional[List[str]]) -> bool:
    """Empty/None scope means 'all sections' (§2.2 scoped access)."""
    return not scoped_ids or section_id in scoped_ids


def get_instructions(
    db, user_id: str, scoped_ids: Optional[List[str]] = None,
    section_id: Optional[str] = None, merged: bool = False,
) -> dict:
    """Return Instruction sections in full — no chunking, no ranking (§1)."""
    stmt = (
        select(Section)
        .where(Section.user_id == user_id, Section.type == "instruction")
        .order_by(Section.created_at)
    )
    if section_id:
        stmt = stmt.where(Section.id == section_id)

    sections = db.execute(stmt).scalars().all()
    if section_id:
        if not sections:
            raise SectionNotFound(f"Instruction section {section_id} not found")
        if not _allowed(section_id, scoped_ids):
            raise AccessDenied("This API key is not scoped to that section")

    visible = [s for s in sections if _allowed(s.id, scoped_ids)]

    payload = []
    for section in visible:
        files = db.execute(
            select(File)
            .where(File.section_id == section.id, File.status == "ready")
            .order_by(File.created_at)
        ).scalars().all()
        body = "\n\n".join(f.raw_text for f in files if f.raw_text)
        payload.append({
            "section_id": section.id,
            "name": section.name,
            "description": section.description,
            "content": body,
            "file_count": len(files),
            "char_count": len(body),
        })

    result = {
        "sections": payload,
        "total_sections": len(payload),
        "total_chars": sum(p["char_count"] for p in payload),
    }
    if merged:
        # Convenience for agents that want one system-prompt blob.
        result["merged_content"] = "\n\n".join(
            f"# {p['name']}\n{p['content']}" for p in payload if p["content"]
        )
    return result


def search_memory(
    db, user_id: str, query: str, section_id: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K, scoped_ids: Optional[List[str]] = None,
    min_score: float = 0.0,
) -> dict:
    """Vector search over Memory chunks; returns only relevant fragments (§1).

    Scales from tens to thousands of files without logic changes because ranking
    happens inside Postgres via the HNSW index (§4), not in Python.
    """
    query = (query or "").strip()
    if not query:
        raise ValueError("query must not be empty")

    top_k = max(1, min(int(top_k or DEFAULT_TOP_K), MAX_TOP_K))

    if section_id:
        section = db.execute(
            select(Section).where(Section.id == section_id, Section.user_id == user_id)
        ).scalars().first()
        if section is None:
            raise SectionNotFound(f"Section {section_id} not found")
        if section.type != "memory":
            raise ValueError("Search applies to Memory sections only")
        if not _allowed(section_id, scoped_ids):
            raise AccessDenied("This API key is not scoped to that section")

    vector = embed_query(query)

    # cosine_distance ranges 0..2; similarity = 1 - distance.
    distance = Chunk.embedding.cosine_distance(vector).label("distance")
    stmt = (
        select(Chunk, distance, File.filename, Section.name)
        .join(File, File.id == Chunk.file_id)
        .join(Section, Section.id == Chunk.section_id)
        .where(Chunk.user_id == user_id, Section.type == "memory")
    )
    if section_id:
        stmt = stmt.where(Chunk.section_id == section_id)
    elif scoped_ids:
        # A key restricted to certain sections must not leak others.
        stmt = stmt.where(Chunk.section_id.in_(scoped_ids))

    rows = db.execute(stmt.order_by(distance).limit(top_k)).all()

    results = []
    for chunk, dist, filename, section_name in rows:
        score = round(1.0 - float(dist), 4)
        if score < min_score:
            continue
        results.append({
            "chunk_id": chunk.id,
            "section_id": chunk.section_id,
            "section_name": section_name,
            "file_id": chunk.file_id,
            "filename": filename,
            "ordinal": chunk.ordinal,
            "text": chunk.text,
            "score": score,
        })

    return {
        "query": query,
        "results": results,
        "result_count": len(results),
        "top_score": results[0]["score"] if results else None,
    }
