import hashlib
import secrets
from datetime import UTC, timedelta
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import db_session
from app.models import LoginSession, User, now

COOKIE = "studyloom_refresh"
AUTH_PATH = "/api/auth"
ISSUER = "studyloom"
bearer = HTTPBearer(auto_error=False)
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(secrets.token_urlsafe(32))
Db = Annotated[Session, Depends(db_session)]


def invalid_session() -> HTTPException:
    return HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def expired(session: LoginSession) -> bool:
    return session.expires_at.replace(tzinfo=UTC) <= now()


def user_view(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


def auth_response(db: Session, user: User, response: Response, session: LoginSession | None = None):
    cfg = settings()
    token = secrets.token_urlsafe(48)
    if session is None:
        db.flush()
        session = LoginSession(
            user_id=user.id,
            expires_at=now() + timedelta(days=cfg.refresh_days),
            refresh_digest=digest(token),
        )
        db.add(session)
    else:
        session.refresh_digest = digest(token)
    db.commit()
    access_token = jwt.encode(
        {
            "sub": user.id,
            "sid": session.id,
            "iss": ISSUER,
            "iat": now(),
            "exp": now() + timedelta(minutes=cfg.access_minutes),
        },
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=max(0, int((session.expires_at.replace(tzinfo=UTC) - now()).total_seconds())),
        path=AUTH_PATH,
        secure=cfg.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return {"access_token": access_token, "user": user_view(user)}


def current_user(
    db: Db,
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if auth is None:
        raise invalid_session()
    try:
        claims = jwt.decode(
            auth.credentials,
            settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "sid"]},
        )
        if not isinstance(claims["sid"], str) or len(claims["sid"]) != 32:
            raise invalid_session()
    except jwt.InvalidTokenError:
        raise invalid_session() from None
    session = db.get(LoginSession, claims["sid"])
    if session is None or session.revoked or expired(session) or claims["sub"] != session.user_id:
        raise invalid_session()
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise invalid_session()
    return user


Current = Annotated[User, Depends(current_user)]


def administrator(user: Current) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


def learner(user: Current) -> User:
    if user.role != "student":
        raise HTTPException(403, "Student access required.")
    return user


Admin = Annotated[User, Depends(administrator)]
Student = Annotated[User, Depends(learner)]


@lru_cache
def redis_client() -> Redis:
    return Redis.from_url(settings().redis_url, socket_connect_timeout=2, socket_timeout=2)


def limit(bucket: str, identity: str, maximum: int) -> None:
    if settings().app_env == "test":
        return
    try:
        key = f"studyloom:limit:{bucket}:{digest(identity)}"
        count, ttl = redis_client().eval(
            "local n=redis.call('INCR',KEYS[1]); "
            "if n==1 then redis.call('EXPIRE',KEYS[1],60) end; "
            "return {n,redis.call('TTL',KEYS[1])}",
            1,
            key,
        )
    except RedisError:
        raise HTTPException(503, "Temporarily unavailable. Please try again.") from None
    if count > maximum:
        raise HTTPException(
            429,
            "Too many requests. Please try again shortly.",
            headers={"Retry-After": str(max(1, ttl))},
        )


def auth_limit(request: Request, bucket: str, email: str = ""):
    address = request.client.host if request.client else "unknown"
    maximum = settings().auth_requests_per_minute
    limit(f"auth:{bucket}:ip", address, maximum)
    if email:
        limit(f"auth:{bucket}:account", email.casefold(), maximum)


def refresh_session(db: Session, request: Request) -> LoginSession | None:
    if request.headers.get("X-Studyloom-Request") != "1":
        raise HTTPException(403, "Invalid session request.")
    token = request.cookies.get(COOKIE)
    if token and len(token) <= 100:
        return db.scalar(
            select(LoginSession)
            .where(LoginSession.refresh_digest == digest(token))
            .with_for_update()
        )
    return None
