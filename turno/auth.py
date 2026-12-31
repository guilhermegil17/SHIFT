"""Autenticação segura: hash de senhas (scrypt), cookies assinados e guards."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

from fastapi import Request, Response

from turno.config import SESSION_COOKIE_NAME, SESSION_MAX_AGE_SECONDS, get_secret_key

_SECRET_KEY = get_secret_key().encode("utf-8")


def hash_password(password: str) -> str:
    """Gera hash seguro usando scrypt (stdlib Python)."""
    salt = secrets.token_hex(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=2**14,
        r=8,
        p=1,
    )
    return f"scrypt${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica senha contra hash scrypt com comparação em tempo constante."""
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=2**14,
            r=8,
            p=1,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _sign(payload_b64: str) -> str:
    sig = hmac.new(_SECRET_KEY, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def create_session_token(user_id: str, tipo: str) -> str:
    """Cria token de sessão assinado com HMAC-SHA256."""
    import time

    payload = {
        "uid": user_id,
        "tipo": tipo,
        "exp": int(time.time()) + SESSION_MAX_AGE_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    signature = _sign(payload_b64)
    return f"{payload_b64}.{signature}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    """Valida assinatura e expiração do token de sessão."""
    import time

    if not token or "." not in token:
        return None
    payload_b64, sig = token.split(".", 1)
    expected_sig = _sign(payload_b64)
    if not hmac.compare_digest(sig, expected_sig):
        return None

    try:
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def set_session_cookie(response: Response, user: dict[str, Any]) -> None:
    """Define cookie HttpOnly com a sessão do utilizador."""
    token = create_session_token(user["id"], user["tipo"])
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    """Remove o cookie de sessão."""
    response.delete_cookie(key=SESSION_COOKIE_NAME)


def get_session_user_id(request: Request) -> str | None:
    """Extrai user_id autenticado da requisição atual."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    payload = verify_session_token(token)
    if not payload:
        return None
    return payload.get("uid")


def sanitize_user(user: dict[str, Any] | None) -> dict[str, Any] | None:
    """Remove o hash da senha antes de expor dados do utilizador."""
    if not user:
        return None
    return {k: v for k, v in user.items() if k != "senha"}
