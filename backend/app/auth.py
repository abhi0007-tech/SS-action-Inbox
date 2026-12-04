import hashlib
import os
import secrets
import time
from collections import defaultdict, deque
from threading import BoundedSemaphore, Lock

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import get_db
from .models import LoginSession, User

router = APIRouter(prefix="/api/auth")
COOKIE = "inbox_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# Verify missing users against a real hash to reduce account-existence timing differences.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))
attempts = defaultdict(deque)
attempt_lock = Lock()
password_slot = BoundedSemaphore(1)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


def check_browser_request(request: Request):
    # A cross-site HTML form cannot set this header. Disallowed origins cannot
    # pass CORS preflight. Protect login and multipart uploads as well as JSON.
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if request.headers.get("X-Inbox-Request") != "1":
            raise HTTPException(403, "Missing request protection header.")


def throttle(request: Request):
    now = time.monotonic()
    address = request.client.host if request.client else "unknown"
    with attempt_lock:
        for key in list(attempts):
            while attempts[key] and attempts[key][0] < now - 300:
                attempts[key].popleft()
            if not attempts[key]:
                del attempts[key]
        queue = attempts[address]
        if len(queue) >= 20:
            raise HTTPException(429, "Too many sign-in attempts. Try again in five minutes.")
        queue.append(now)


def token_digest(token):
    # A leaked session table must not expose usable bearer tokens.
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE, "")
    session = db.get(LoginSession, token_digest(token)) if token else None
    if session is None or session.expires_at <= int(time.time()):
        raise HTTPException(401, "Please sign in to continue.")
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(401, "Please sign in to continue.")
    return user


def start_session(user, request, response, db):
    old_token = request.cookies.get(COOKIE)
    if old_token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_digest(old_token)))
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= int(time.time())))
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_digest(token), user_id=user.id,
                        expires_at=int(time.time()) + SESSION_SECONDS))
    db.commit()
    secure = os.getenv("COOKIE_SECURE", "true" if os.getenv("RENDER") else "false").lower() == "true"
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=secure, samesite="lax", path="/api")
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/register", response_model=UserOut, status_code=201, dependencies=[Depends(throttle)])
def register(credentials: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    with password_slot:
        password_hash = hasher.hash(credentials.password)
    user = User(username=credentials.username, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That username is unavailable.")
    return start_session(user, request, response, db)


@router.post("/login", response_model=UserOut, dependencies=[Depends(throttle)])
def login(credentials: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == credentials.username))
    try:
        with password_slot:
            hasher.verify(user.password_hash if user else DUMMY_HASH, credentials.password)
    except VerificationError:
        raise HTTPException(401, "Incorrect username or password.")
    if user is None:
        raise HTTPException(401, "Incorrect username or password.")
    if hasher.check_needs_rehash(user.password_hash):
        with password_slot:
            user.password_hash = hasher.hash(credentials.password)
    return start_session(user, request, response, db)


@router.get("/me", response_model=UserOut)
def me(response: Response, user: User = Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_digest(token)))
        db.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(COOKIE, path="/api")
    return response
