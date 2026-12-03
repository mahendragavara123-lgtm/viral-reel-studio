from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import COOKIE, get_current_user
from ..models import User
from ..ratelimit import client_ip, rate_limit
from ..schemas.api import LoginIn, PasswordIn, ProfileIn, SignupIn
from ..security import create_session_token, hash_password, verify_password
from ..storage import get_storage

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "settings": u.settings or {}, "created_at": u.created_at.isoformat()}


def _set_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(COOKIE, token, httponly=True, secure=s.cookie_secure, samesite=s.cookie_samesite,
                    max_age=s.session_hours * 3600, path="/")


@router.post("/signup")
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit("signup", client_ip(request), 10, 3600)
    email = body.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    u = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=hash_password(body.password),
             settings={"default_preset": "instagram_reel", "auto_render": True})
    db.add(u)
    db.commit()
    token = create_session_token(u.id)
    _set_cookie(response, token)
    return {"user": user_out(u), "token": token}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit("login", client_ip(request), 20, 600)
    u = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    token = create_session_token(u.id)
    _set_cookie(response, token)
    return {"user": user_out(u), "token": token}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()
    st = dict(user.settings or {})
    if body.default_preset is not None:
        st["default_preset"] = body.default_preset
    if body.auto_render is not None:
        st["auto_render"] = body.auto_render
    user.settings = st
    db.commit()
    return user_out(user)


@router.post("/password")
def change_password(body: PasswordIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rate_limit("pw", user.id, 10, 3600)
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.delete("/me")
def delete_account(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..models import MediaAsset

    st = get_storage()
    for a in db.query(MediaAsset).filter(MediaAsset.user_id == user.id).all():
        try:
            st.delete(a.storage_key)
        except Exception:
            pass
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
