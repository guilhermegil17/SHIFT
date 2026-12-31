"""Configurações centrais da aplicação Turno."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
DB_PATH = Path(os.environ.get("TURNO_DB_PATH", str(DATA_DIR / "turno.db")))
SECRET_KEY_PATH = DATA_DIR / ".secret_key"

SESSION_COOKIE_NAME = "turno_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 dias


def get_secret_key() -> str:
    """Obtém ou gera uma chave secreta persistente para assinar cookies."""
    env_key = os.environ.get("TURNO_SECRET_KEY")
    if env_key:
        return env_key

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SECRET_KEY_PATH.exists():
        stored = SECRET_KEY_PATH.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_hex(32)
    SECRET_KEY_PATH.write_text(generated, encoding="utf-8")
    try:
        os.chmod(SECRET_KEY_PATH, 0o600)
    except OSError:
        pass
    return generated
