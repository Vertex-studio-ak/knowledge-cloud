"""Registration, login, logout, and current-user endpoints."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import re

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import SESSION_COOKIE, SESSION_TTL_HOURS
from ..core.deps import current_user
from ..core.security import create_session_token, hash_password, verify_password
from ..db.models import User
from ..db.session import get_session
from ..services.quota import limit_for

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE, token,
        httponly=True,           # not readable by JS -> XSS cannot steal the session
        samesite="lax",
        secure=False,            # set True behind HTTPS in production
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )


def _public(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "plan": user.plan,
        "storage_used_bytes": user.storage_used_bytes,
        "storage_limit_bytes": limit_for(user),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _password_problem(password: str) -> Optional[str]:
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain both letters and digits"
    return None


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, response: Response, db: Session = Depends(get_session)):
    email = payload.email.lower().strip()
    problem = _password_problem(payload.password)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, problem)

    exists = db.execute(select(User).where(User.email == email)).scalars().first()
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()

    _set_cookie(response, create_session_token(user.id))
    return {"user": _public(user)}


@router.post("/login")
def login(payload: LoginIn, response: Response, db: Session = Depends(get_session)):
    email = payload.email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalars().first()
    # Same message for unknown email and bad password: no account enumeration.
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    _set_cookie(response, create_session_token(user.id))
    return {"user": _public(user)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"user": _public(user)}
