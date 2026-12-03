"""Password hashing, session tokens and signed file URLs."""
import hashlib
import hmac
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings

ALGO = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_session_token(user_id: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=s.session_hours), "typ": "session"}
    return jwt.encode(payload, s.secret_key, algorithm=ALGO)


UPLOAD_TOKEN_MINUTES = 30


def create_upload_token(user_id: str) -> str:
    """Short-lived token that can ONLY upload media. Lets the browser send large files straight to the API
    host (bypassing a frontend proxy such as Vercel's, which caps request bodies) without exposing the session."""
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(minutes=UPLOAD_TOKEN_MINUTES), "typ": "upload"}
    return jwt.encode(payload, get_settings().secret_key, algorithm=ALGO)


def _decode(token: str, typ: str) -> str | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != typ:
        return None
    return payload.get("sub")


def decode_session_token(token: str) -> str | None:
    return _decode(token, "session")


def decode_upload_token(token: str) -> str | None:
    return _decode(token, "upload")


def _file_sig(asset_id: str, exp: int, disposition: str) -> str:
    key = hashlib.sha256(("files:" + get_settings().secret_key).encode()).digest()
    msg = f"{asset_id}:{exp}:{disposition}".encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:40]


def sign_file(asset_id: str, disposition: str = "inline", ttl: int | None = None) -> tuple[int, str]:
    exp = int(time.time()) + (ttl or get_settings().signed_url_ttl)
    # round expiry so URLs are stable for a while (lets browsers cache media)
    exp = exp - exp % 600 + 600
    return exp, _file_sig(asset_id, exp, disposition)


def verify_file_sig(asset_id: str, exp: int, disposition: str, sig: str) -> bool:
    if exp < time.time():
        return False
    return hmac.compare_digest(_file_sig(asset_id, exp, disposition), sig)
