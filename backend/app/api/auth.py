from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models import User
from app.schemas import Credentials, Registration
from app.security import (
    AUTH_PATH,
    COOKIE,
    Current,
    Db,
    auth_limit,
    auth_response,
    dummy_hash,
    expired,
    invalid_session,
    passwords,
    refresh_session,
    user_view,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/config")
def config():
    return {"registration_open": settings().registration_open}


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, response: Response, db: Db):
    email = data.email.casefold()
    auth_limit(request, "register", email)
    if not settings().registration_open:
        raise HTTPException(403, "Student registration is closed.")
    user = User(email=email, name=data.name, password_hash=passwords.hash(data.password))
    db.add(user)
    try:
        return auth_response(db, user, response)
    except IntegrityError:
        raise HTTPException(409, "An account with this email already exists.") from None


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db: Db):
    email = data.email.casefold()
    auth_limit(request, "login", email)
    user = db.scalar(select(User).where(User.email == email))
    valid, replacement = passwords.verify_and_update(
        data.password, user.password_hash if user else dummy_hash
    )
    if not valid or user is None or not user.active:
        raise HTTPException(401, "Email or password is incorrect.")
    if replacement:
        user.password_hash = replacement
    return auth_response(db, user, response)


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Db):
    session = refresh_session(db, request)
    if not session or session.revoked or expired(session):
        raise invalid_session()
    user = db.get(User, session.user_id)
    if user is None or not user.active:
        raise invalid_session()
    return auth_response(db, user, response, session)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db):
    session = refresh_session(db, request)
    if session:
        session.revoked = True
        db.commit()
    response.delete_cookie(
        COOKIE, path=AUTH_PATH, secure=settings().cookie_secure, httponly=True, samesite="strict"
    )


@router.get("/me")
def me(user: Current):
    return user_view(user)
