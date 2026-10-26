"""MOCK HR sign-in.

This is deliberately not real authentication: HR picks a known email and gets a
bearer token. It exists so the API can enforce who may call HR endpoints, and
so candidates (who only hold an invite token) can never reach them.
"""
import secrets

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .db import get_db
from .models import HRSession, HRUser


def mint_session(db: Session, email: str) -> tuple[str, HRUser]:
    user = db.query(HRUser).filter(HRUser.email == email.lower().strip()).first()
    if not user:
        raise HTTPException(status_code=401, detail="Unknown HR user")
    token = secrets.token_urlsafe(32)
    db.add(HRSession(token=token, hr_user_id=user.id))
    db.commit()
    return token, user


def require_hr(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> HRUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="HR sign-in required")
    token = authorization.split(" ", 1)[1].strip()
    session = db.get(HRSession, token)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired HR session")
    return session.user
