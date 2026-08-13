"""SQLAlchemy models.

Multi-tenancy note: every tenant-owned table carries `user_id` directly, even
when it could be derived through a JOIN (e.g. chunks -> files -> sections).
This is deliberate: isolation then never depends on a developer remembering to
write the right JOIN, and it lets us index (user_id, ...) for fast scoped scans.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index,
    Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ..config import EMBED_DIM


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    plan: Mapped[str] = mapped_column(String(32), default="free", nullable=False)
    storage_used_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sections: Mapped[List["Section"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Section(Base):
    """A knowledge container. Type is immutable after creation by design:
    switching type would invalidate the chunk/embedding state."""
    __tablename__ = "sections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # 'instruction' | 'memory'
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="sections")
    files: Mapped[List["File"]] = relationship(back_populates="section", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_section_user_name"),
        CheckConstraint("type IN ('instruction','memory')", name="ck_section_type"),
        Index("ix_sections_user_type", "user_id", "type"),
    )


class File(Base):
    """An uploaded document or a hand-typed note (source='note')."""
    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    section_id: Mapped[str] = mapped_column(ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(400), nullable=False)
    mime_type: Mapped[Optional[str]] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="upload", nullable=False)  # upload|note
    storage_path: Mapped[Optional[str]] = mapped_column(Text)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    # queued | processing | ready | error  -> drives the UI status indicator
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    section: Mapped[Section] = relationship(back_populates="files")
    chunks: Mapped[List["Chunk"]] = relationship(back_populates="file", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("status IN ('queued','processing','ready','error')", name="ck_file_status"),
        Index("ix_files_user_section", "user_id", "section_id"),
        Index("ix_files_status", "status"),
    )


class Chunk(Base):
    """A text fragment with its embedding. Only Memory sections produce chunks."""
    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    section_id: Mapped[str] = mapped_column(ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding = mapped_column(Vector(EMBED_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    file: Mapped[File] = relationship(back_populates="chunks")

    __table_args__ = (
        Index("ix_chunks_user_section", "user_id", "section_id"),
        Index("ix_chunks_file", "file_id"),
    )


class ApiKey(Base):
    """API keys are stored as SHA-256 hashes.

    Why SHA-256 and not bcrypt: authenticating a bearer token requires locating
    the row *by the secret*. A bcrypt hash is salted per row, so that would mean
    bcrypt-comparing against every key in the table on every request. We instead
    store a non-secret prefix for O(1) indexed lookup plus a SHA-256 hash of the
    full key for constant-time verification. The key is 256 bits of CSPRNG
    entropy, so the brute-force resistance bcrypt buys for human passwords is
    not needed here.
    """
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # NULL/empty => access to all sections; otherwise a whitelist of section ids
    scoped_section_ids: Mapped[Optional[list]] = mapped_column(JSONB)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_api_keys_user", "user_id"),)

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None


class RequestLog(Base):
    """Every agent-facing API call is logged here; powers the analytics module."""
    __tablename__ = "request_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    api_key_id: Mapped[Optional[str]] = mapped_column(String(36))
    endpoint: Mapped[str] = mapped_column(String(120), nullable=False)
    method: Mapped[str] = mapped_column(String(10), default="POST", nullable=False)
    section_id: Mapped[Optional[str]] = mapped_column(String(36))
    query_text: Mapped[Optional[str]] = mapped_column(Text)
    top_k: Mapped[Optional[int]] = mapped_column(Integer)
    result_count: Mapped[Optional[int]] = mapped_column(Integer)
    top_score: Mapped[Optional[float]] = mapped_column()
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer)
    status_code: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    transport: Mapped[str] = mapped_column(String(20), default="rest", nullable=False)  # rest|mcp
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    __table_args__ = (
        Index("ix_logs_user_created", "user_id", "created_at"),
        Index("ix_logs_user_endpoint", "user_id", "endpoint"),
    )


class Job(Base):
    """DB-backed processing queue.

    A DB table rather than in-process background tasks so that status survives a
    restart and a crashed job can be retried instead of silently vanishing.
    """
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("state IN ('pending','running','done','failed')", name="ck_job_state"),
        Index("ix_jobs_state", "state"),
    )
