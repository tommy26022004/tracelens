"""Local reviewer accounts and short-lived database-backed sessions."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings

router = APIRouter()
SESSION_HOURS = 8


def dsn() -> str:
    return settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def ensure_auth_tables(connection: psycopg.Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reviewer_accounts (
            username TEXT PRIMARY KEY,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reviewer_sessions (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL REFERENCES reviewer_accounts(username),
            expires_at TIMESTAMPTZ NOT NULL
        )
    """)


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1000)


@router.post("/login")
def login(payload: LoginInput) -> dict[str, str]:
    try:
        with psycopg.connect(dsn()) as connection:
            ensure_auth_tables(connection)
            row = connection.execute("SELECT salt, password_hash FROM reviewer_accounts WHERE username = %s", (payload.username,)).fetchone()
            if not row or not hmac.compare_digest(hash_password(payload.password, row[0]), row[1]):
                raise HTTPException(401, "Invalid reviewer credentials")
            token = secrets.token_urlsafe(32)
            expires = datetime.now(UTC) + timedelta(hours=SESSION_HOURS)
            connection.execute("INSERT INTO reviewer_sessions (token_hash, username, expires_at) VALUES (%s, %s, %s)",
                               (hashlib.sha256(token.encode()).hexdigest(), payload.username, expires))
    except psycopg.Error as error:
        raise HTTPException(503, "Reviewer authentication unavailable") from error
    return {"token": token, "reviewer": payload.username, "expires_at": expires.isoformat()}


def current_reviewer(authorization: Annotated[str | None, Header()] = None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Reviewer sign-in required")
    token = authorization[7:]
    if len(token) < 32:
        raise HTTPException(401, "Invalid reviewer session")
    try:
        with psycopg.connect(dsn()) as connection:
            ensure_auth_tables(connection)
            row = connection.execute("SELECT username FROM reviewer_sessions WHERE token_hash = %s AND expires_at > NOW()",
                                     (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    except psycopg.Error as error:
        raise HTTPException(503, "Reviewer authentication unavailable") from error
    if not row:
        raise HTTPException(401, "Reviewer session expired or invalid")
    return row[0]


@router.get("/me")
def me(reviewer: Annotated[str, Depends(current_reviewer)]) -> dict[str, str]:
    return {"reviewer": reviewer}


@router.post("/logout", status_code=204)
def logout(authorization: Annotated[str | None, Header()] = None) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        return
    try:
        with psycopg.connect(dsn()) as connection:
            connection.execute("DELETE FROM reviewer_sessions WHERE token_hash = %s",
                               (hashlib.sha256(authorization[7:].encode()).hexdigest(),))
    except psycopg.Error as error:
        raise HTTPException(503, "Reviewer logout unavailable") from error
