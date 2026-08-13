"""API key management (§2.2): multiple keys, revocation, scoped access."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..config import API_PREFIX
from ..core.deps import user_scope
from ..core.security import generate_api_key
from ..db.models import ApiKey, Section
from ..db.session import TenantScope

router = APIRouter(prefix=f"{API_PREFIX}/keys", tags=["developer"])


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    scoped_section_ids: Optional[List[str]] = Field(
        default=None,
        description="Restrict this key to these sections. Omit/empty = all sections.",
    )


class KeyPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    scoped_section_ids: Optional[List[str]] = None


def _serialize(key: ApiKey, section_names: Optional[dict] = None) -> dict:
    scoped = list(key.scoped_section_ids or [])
    return {
        "id": key.id,
        "name": key.name,
        # Only the prefix is ever returned after creation.
        "key_prefix": key.key_prefix,
        "masked": f"{key.key_prefix}{'•' * 12}",
        "scoped_section_ids": scoped,
        "scoped_section_names": [section_names.get(s, s) for s in scoped] if section_names else [],
        "scope_label": "All sections" if not scoped else f"{len(scoped)} section(s)",
        "revoked": key.revoked_at is not None,
        "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "request_count": key.request_count,
        "created_at": key.created_at.isoformat() if key.created_at else None,
    }


def _section_names(scope: TenantScope) -> dict:
    return {s.id: s.name for s in scope.all(Section)}


def _validate_scope(scope: TenantScope, section_ids: Optional[List[str]]) -> Optional[List[str]]:
    """Reject unknown/foreign section ids rather than silently ignoring them."""
    if not section_ids:
        return None
    owned = {s.id for s in scope.all(Section)}
    unknown = [s for s in section_ids if s not in owned]
    if unknown:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Unknown section id(s): {', '.join(unknown)}",
        )
    return list(dict.fromkeys(section_ids))


@router.get("")
def list_keys(scope: TenantScope = Depends(user_scope)):
    names = _section_names(scope)
    rows = scope.db.query(ApiKey).filter(ApiKey.user_id == scope.user_id) \
        .order_by(ApiKey.created_at.desc()).all()
    return {"keys": [_serialize(k, names) for k in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_key(payload: KeyIn, scope: TenantScope = Depends(user_scope)):
    scoped = _validate_scope(scope, payload.scoped_section_ids)
    plaintext, prefix, key_hash = generate_api_key()

    key = ApiKey(
        user_id=scope.user_id, name=payload.name.strip(),
        key_prefix=prefix, key_hash=key_hash, scoped_section_ids=scoped,
    )
    scope.db.add(key)
    scope.commit()

    data = _serialize(key, _section_names(scope))
    # The only time the plaintext exists outside the caller's client.
    data["api_key"] = plaintext
    data["warning"] = "Store this key now — it cannot be retrieved again."
    return data


@router.patch("/{key_id}")
def update_key(key_id: str, payload: KeyPatch, scope: TenantScope = Depends(user_scope)):
    key = scope.db.query(ApiKey).filter(
        ApiKey.id == key_id, ApiKey.user_id == scope.user_id
    ).first()
    if key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")

    if payload.name is not None:
        key.name = payload.name.strip()
    if payload.scoped_section_ids is not None:
        key.scoped_section_ids = _validate_scope(scope, payload.scoped_section_ids)
    scope.commit()
    return _serialize(key, _section_names(scope))


@router.post("/{key_id}/revoke")
def revoke_key(key_id: str, scope: TenantScope = Depends(user_scope)):
    key = scope.db.query(ApiKey).filter(
        ApiKey.id == key_id, ApiKey.user_id == scope.user_id
    ).first()
    if key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(timezone.utc)
        scope.commit()
    return _serialize(key, _section_names(scope))


@router.delete("/{key_id}")
def delete_key(key_id: str, scope: TenantScope = Depends(user_scope)):
    key = scope.db.query(ApiKey).filter(
        ApiKey.id == key_id, ApiKey.user_id == scope.user_id
    ).first()
    if key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    scope.db.delete(key)
    scope.commit()
    return {"deleted": key_id}
