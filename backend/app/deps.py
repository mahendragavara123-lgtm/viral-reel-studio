from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .security import decode_session_token, decode_upload_token

COOKIE = "vrs_session"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    bearer = auth[7:] if auth.lower().startswith("bearer ") else None
    if bearer:
        token = bearer
    elif request.method in UNSAFE and request.headers.get("x-vrs-client") != "web":
        # Cookie-authenticated state changes must come from our frontend (CSRF protection):
        # browsers never let a cross-site form or simple request set this custom header.
        raise HTTPException(status_code=403, detail="Missing client header")
    uid = decode_session_token(token) if token else None
    if not uid:
        raise HTTPException(status_code=401, detail="Not signed in")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status_code=401, detail="Account not found")
    return user


def get_upload_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Upload endpoint auth: a normal session, or a short-lived upload-only bearer token."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        uid = decode_upload_token(auth[7:])
        if uid:
            user = db.get(User, uid)
            if not user:
                raise HTTPException(status_code=401, detail="Account not found")
            return user
    return get_current_user(request, db)
