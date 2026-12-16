"""Signed session tokens. The browser never holds this token: the Next.js BFF
keeps it in an httpOnly cookie and adds `Authorization: Bearer` server-side.

Two ways in: phone + PIN (people who accepted an invite) and, when DEMO_LOGIN is on, picking a
demo user. A token carries the user's session_version: bumping it (new PIN, removed from Awaaz)
ends every session they have.
"""
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)
ALGO = "HS256"


def session_seconds(long: bool = False) -> int:
    """Demo sessions last AUTH_TOKEN_HOURS; phone + PIN sessions SESSION_DAYS, so someone working
    without signal for days is not signed out."""
    s = get_settings()
    return s.session_days * 86400 if long else s.auth_token_hours * 3600


def issue_token(user: User, long: bool = False) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": str(user.id), "role": user.role, "sv": user.session_version or 0, "iat": now,
              "exp": now + timedelta(seconds=session_seconds(long))}
    return jwt.encode(claims, s.auth_secret, algorithm=ALGO)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        claims = jwt.decode(creds.credentials, get_settings().auth_secret, algorithms=[ALGO])
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or invalid") from e
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This account is no longer active")
    if claims.get("sv", 0) != (user.session_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Signed out: please sign in again")
    return user
