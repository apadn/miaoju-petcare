"""账号密码认证与签名 Cookie 会话。"""

import hashlib
import hmac
import os
import secrets
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .db import get_db
from .utils import now_str

COOKIE_NAME = "miaoju_session"
SESSION_MAX_AGE = 7 * 24 * 3600
PBKDF2_ROUNDS = 200_000

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthPayload(BaseModel):
    username: str
    password: str


def _secret(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = 'auth_secret'").fetchone()
    return row["value"] if row else ""


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(stored: str, password: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _sign(nonce: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256).hexdigest()


def _token_valid(request: Request, conn: sqlite3.Connection) -> bool:
    token = request.cookies.get(COOKIE_NAME, "")
    if "." not in token:
        return False
    nonce, signature = token.split(".", 1)
    return bool(nonce) and hmac.compare_digest(signature, _sign(nonce, _secret(conn)))


def is_authenticated(request: Request, conn: sqlite3.Connection) -> bool:
    return _token_valid(request, conn)


def current_username(request: Request, conn: sqlite3.Connection) -> str | None:
    if not _token_valid(request, conn):
        return None
    row = conn.execute("SELECT username FROM users ORDER BY id LIMIT 1").fetchone()
    return row["username"] if row else None


def _secure_cookie() -> bool:
    return os.environ.get("TRUST_PROXY") == "1" or os.environ.get("COOKIE_SECURE") == "1"


def _session_response(content: dict, conn: sqlite3.Connection, username: str) -> JSONResponse:
    response = JSONResponse(content)
    nonce = secrets.token_urlsafe(32)
    token = f"{nonce}.{_sign(nonce, _secret(conn))}"
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_secure_cookie(),
        path="/",
    )
    return response


@router.get("/status")
def auth_status(request: Request):
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        authenticated = _token_valid(request, conn)
        return {
            "initialized": count > 0,
            "authenticated": authenticated,
            "username": current_username(request, conn) if authenticated else None,
        }


@router.post("/register")
def register(payload: AuthPayload):
    username = payload.username.strip()
    if not 1 <= len(username) <= 32:
        raise HTTPException(400, "用户名需为 1~32 个字符")
    if len(payload.password) < 8:
        raise HTTPException(400, "密码至少 8 位")

    with get_db() as conn:
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise HTTPException(403, "账号已初始化，请直接登录")
        conn.execute(
            "INSERT INTO users(username, password_hash, created_at) VALUES(?, ?, ?)",
            (username, hash_password(payload.password), now_str()),
        )
        return _session_response({"ok": True, "username": username}, conn, username)


@router.post("/login")
def login(payload: AuthPayload):
    with get_db() as conn:
        row = conn.execute(
            "SELECT username, password_hash FROM users ORDER BY id LIMIT 1"
        ).fetchone()
        if not row:
            raise HTTPException(400, "尚未注册账号")
        if payload.username.strip() != row["username"] or not verify_password(
            row["password_hash"], payload.password
        ):
            raise HTTPException(401, "用户名或密码错误")
        return _session_response({"ok": True, "username": row["username"]}, conn, row["username"])


@router.post("/logout")
def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE_NAME, path="/")
    return response
