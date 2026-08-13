"""FastAPI dependencies: session auth (browser) and API-key auth (agents).

Two distinct principals:
  * `current_user`     - a logged-in human in the dashboard (cookie session)
  * `current_principal`- an external agent/developer holding an API key

Both resolve to a TenantScope so downstream code cannot bypass isolation.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import SESSION_COOKIE
from ..db.models import ApiKey, User
from ..db.session import TenantScope, get_session
from .security import api_keys_match, decode_session_token, hash_api_key


@dataclass
class Principal:
    """Who is calling, and what they may reach."""
    user: User
    api_key: Optional[ApiKey] = None
    scoped_section_ids: list = field(default_factory=list)

    @property
    def user_id(self) -> str:
        return self.user.id

    @property
    def is_agent(self) -> bool:
        return self.api_key is not None


# --- browser session ------------------------------------------------------
def current_user(request: Request, db: Session = Depends(get_session)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user_id = decode_session_token(token)
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user


def current_user_optional(request: Request, db: Session = Depends(get_session)) -> Optional[User]:
    try:
        return current_user(request, db)
    except HTTPException:
        return None


def user_scope(
    user: User = Depends(current_user), db: Session = Depends(get_session)
) -> TenantScope:
    return TenantScope(db, user.id)


# --- API key (agents / developers) ---------------------------------------
def _extract_bearer(request: Request) -> Optional[str]:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    # Fallbacks some MCP/agent clients use.
    return request.headers.get("x-api-key") or request.query_params.get("api_key")


def current_principal(
    request: Request, db: Session = Depends(get_session)
) -> Principal:
    raw = _extract_bearer(request)
    if not raw:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing API key. Send 'Authorization: Bearer <key>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Indexed lookup on the hash; the prefix narrows it further for large tables.
    candidate = hash_api_key(raw)
    key = db.execute(
        select(ApiKey).where(ApiKey.key_hash == candidate, ApiKey.key_prefix == raw[:16])
    ).scalars().first()

    if key is None or not api_keys_match(candidate, key.key_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    if key.revoked_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This API key has been revoked")

    user = db.get(User, key.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Owner account no longer exists")

    # Usage stamps are best-effort telemetry; never fail the request over them.
    try:
        key.last_used_at = datetime.now(timezone.utc)
        key.request_count = (key.request_count or 0) + 1
        db.commit()
    except Exception:
        db.rollback()

    return Principal(user=user, api_key=key, scoped_section_ids=list(key.scoped_section_ids or []))


def principal_scope(principal: Principal = Depends(current_principal),
                    db: Session = Depends(get_session)) -> TenantScope:
    return TenantScope(db, principal.user_id)
