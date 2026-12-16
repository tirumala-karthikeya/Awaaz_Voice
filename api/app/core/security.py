"""Signed session tokens. The browser never holds this token: the Next.js BFF
keeps it in an httpOnly cookie and adds `Authorization: Bearer` server-side.

Demo: users pick a demo login. Later: phone OTP or the IMIS / ShikshaLokam login.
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


def issue_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": str(user.id), "role": user.role, "iat": now, "exp": now + timedelta(hours=s.auth_token_hours)}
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
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user
