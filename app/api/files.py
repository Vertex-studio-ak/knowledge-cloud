"""File upload / note creation / edit / delete inside a section.

Uploads return 202 Accepted: bytes are stored and a job queued, then the worker
extracts, chunks and embeds. The client polls status (§2.1).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pathlib import Path

from fastapi import APIRouter, Depends, File as UploadField, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import ALLOWED_EXTENSIONS, API_PREFIX, MAX_UPLOAD_BYTES, STORAGE_DIR
from ..core.deps import current_user, user_scope
from ..db.models import Chunk, File, Section, User
from ..db.session import TenantScope, get_session
from ..services.extract import ExtractionError, extract_text
from ..services.quota import QuotaExceeded, check_can_store
from ..workers.processor import enqueue

router = APIRouter(prefix=f"{API_PREFIX}/sections", tags=["files"])


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)


class FilePatch(BaseModel):
    filename: Optional[str] = Field(default=None, min_length=1, max_length=400)
    content: Optional[str] = None


def _serialize(f: File) -> dict:
    return {
        "id": f.id, "section_id": f.section_id, "filename": f.filename,
        "size_bytes": f.size_bytes, "status": f.status, "source": f.source,
        "error_message": f.error_message, "chunk_count": f.chunk_count,
        "mime_type": f.mime_type,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "preview": (f.raw_text or "")[:280],
    }


def _require_section(scope: TenantScope, section_id: str) -> Section:
    section = scope.get_or_none(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
    return section


def _adjust_usage(scope: TenantScope, delta: int) -> None:
    user = scope.user()
    if user:
        user.storage_used_bytes = max(0, (user.storage_used_bytes or 0) + delta)


@router.post("/{section_id}/files", status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    section_id: str,
    file: UploadFile = UploadField(...),
    scope: TenantScope = Depends(user_scope),
):
    section = _require_section(scope, section_id)

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Unsupported type '{ext or 'unknown'}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    data = await file.read()
    size = len(data)
    if size == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is empty")
    if size > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"File exceeds the {MAX_UPLOAD_BYTES // (1024*1024)} MB per-file limit")

    # Quota is checked BEFORE we accept the bytes, so we can never overshoot.
    user = scope.user()
    try:
        check_can_store(user, size)
    except QuotaExceeded as exc:
        raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, str(exc))

    # Text extraction is synchronous because it is what can fail in a way the
    # user must see immediately (corrupt PDF, scan without OCR).
    try:
        text = extract_text(file.filename or "upload", data)
    except ExtractionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))

    user_dir = STORAGE_DIR / user.id / section_id
    user_dir.mkdir(parents=True, exist_ok=True)

    record = File(
        section_id=section_id, filename=file.filename or "upload",
        mime_type=file.content_type, size_bytes=size, source="upload",
        raw_text=text, status="queued",
    )
    scope.add(record)
    scope.flush()

    path = user_dir / f"{record.id}{ext}"
    path.write_bytes(data)
    record.storage_path = str(path)

    _adjust_usage(scope, size)
    enqueue(scope.db, scope.user_id, record.id)
    scope.commit()

    return _serialize(record)


@router.post("/{section_id}/notes", status_code=status.HTTP_202_ACCEPTED)
def create_note(section_id: str, payload: NoteIn, scope: TenantScope = Depends(user_scope)):
    """Typed-in text — the common case for Instructions sections."""
    _require_section(scope, section_id)
    size = len(payload.content.encode("utf-8"))

    user = scope.user()
    try:
        check_can_store(user, size)
    except QuotaExceeded as exc:
        raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, str(exc))

    record = File(
        section_id=section_id, filename=payload.title.strip(), mime_type="text/plain",
        size_bytes=size, source="note", raw_text=payload.content, status="queued",
    )
    scope.add(record)
    scope.flush()
    _adjust_usage(scope, size)
    enqueue(scope.db, scope.user_id, record.id)
    scope.commit()
    return _serialize(record)


@router.get("/{section_id}/files")
def list_files(section_id: str, scope: TenantScope = Depends(user_scope)):
    _require_section(scope, section_id)
    files = scope.all(File, File.section_id == section_id, order_by=File.created_at.desc())
    return {"files": [_serialize(f) for f in files]}


@router.get("/{section_id}/files/{file_id}")
def get_file(section_id: str, file_id: str, scope: TenantScope = Depends(user_scope)):
    record = scope.get_or_none(File, file_id)
    if record is None or record.section_id != section_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    data = _serialize(record)
    data["content"] = record.raw_text
    return data


@router.patch("/{section_id}/files/{file_id}")
def update_file(section_id: str, file_id: str, payload: FilePatch,
                scope: TenantScope = Depends(user_scope)):
    record = scope.get_or_none(File, file_id)
    if record is None or record.section_id != section_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    if payload.filename is not None:
        record.filename = payload.filename.strip()

    if payload.content is not None:
        new_size = len(payload.content.encode("utf-8"))
        delta = new_size - (record.size_bytes or 0)
        if delta > 0:
            try:
                check_can_store(scope.user(), delta)
            except QuotaExceeded as exc:
                raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, str(exc))
        record.raw_text = payload.content
        record.size_bytes = new_size
        record.status = "queued"          # content changed -> must re-embed
        record.error_message = None
        _adjust_usage(scope, delta)
        enqueue(scope.db, scope.user_id, record.id)

    scope.commit()
    return _serialize(record)


@router.post("/{section_id}/files/{file_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
def reprocess(section_id: str, file_id: str, scope: TenantScope = Depends(user_scope)):
    """Retry a failed file without re-uploading it."""
    record = scope.get_or_none(File, file_id)
    if record is None or record.section_id != section_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    record.status = "queued"
    record.error_message = None
    enqueue(scope.db, scope.user_id, record.id)
    scope.commit()
    return _serialize(record)


@router.delete("/{section_id}/files/{file_id}")
def delete_file(section_id: str, file_id: str, scope: TenantScope = Depends(user_scope)):
    record = scope.get_or_none(File, file_id)
    if record is None or record.section_id != section_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    freed = record.size_bytes or 0
    if record.storage_path:
        try:
            Path(record.storage_path).unlink(missing_ok=True)
        except OSError:
            pass                      # DB record still goes away; orphan file is harmless

    scope.delete(record)              # cascades to chunks
    _adjust_usage(scope, -freed)
    scope.commit()
    return {"deleted": file_id, "freed_bytes": freed}
