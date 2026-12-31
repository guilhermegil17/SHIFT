"""Camada de persistência SQLite e seed de dados de demonstração."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from turno.auth import hash_password
from turno.config import DB_PATH
from turno.utils import calcular_horas_decimal, get_monday, now_ms

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS usuarios (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('gerente', 'funcionario')),
    telefone TEXT NOT NULL DEFAULT '',
    ativo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS turnos (
    id TEXT PRIMARY KEY,
    funcionario_id TEXT NOT NULL,
    data TEXT NOT NULL,
    hora_inicio TEXT NOT NULL,
    hora_fim TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('manha', 'tarde', 'noite')),
    status TEXT NOT NULL CHECK (status IN ('agendado', 'concluido', 'falta', 'atraso')),
    observacoes TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (funcionario_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS trocas (
    id TEXT PRIMARY KEY,
    turno_id TEXT NOT NULL,
    solicitante_id TEXT NOT NULL,
    substituto_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pendente', 'aprovada', 'rejeitada')),
    motivo TEXT NOT NULL DEFAULT '',
    data_solicitacao INTEGER NOT NULL,
    data_resposta INTEGER,
    FOREIGN KEY (turno_id) REFERENCES turnos(id) ON DELETE CASCADE,
    FOREIGN KEY (solicitante_id) REFERENCES usuarios(id),
    FOREIGN KEY (substituto_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS notificacoes (
    id TEXT PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    tipo TEXT NOT NULL,
    mensagem TEXT NOT NULL,
    lida INTEGER NOT NULL DEFAULT 0,
    data INTEGER NOT NULL,
    referencia_id TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS horas_trabalhadas (
    id TEXT PRIMARY KEY,
    turno_id TEXT NOT NULL,
    funcionario_id TEXT NOT NULL,
    data TEXT NOT NULL,
    hora_entrada TEXT NOT NULL,
    hora_saida TEXT NOT NULL,
    total_horas REAL NOT NULL,
    atraso_minutos INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (turno_id) REFERENCES turnos(id) ON DELETE CASCADE,
    FOREIGN KEY (funcionario_id) REFERENCES usuarios(id)
);

CREATE INDEX IF NOT EXISTS idx_turnos_data ON turnos(data);
CREATE INDEX IF NOT EXISTS idx_turnos_func ON turnos(funcionario_id);
CREATE INDEX IF NOT EXISTS idx_trocas_status ON trocas(status);
CREATE INDEX IF NOT EXISTS idx_notificacoes_user ON notificacoes(usuario_id);
CREATE INDEX IF NOT EXISTS idx_horas_func_data ON horas_trabalhadas(funcionario_id, data);
"""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path if db_path is not None else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None, bool_fields: tuple[str, ...] = ()) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    for field in bool_fields:
        if field in data:
            data[field] = bool(data[field])
    return data


def init_db(db_path: Path | None = None, seed_demo: bool = True) -> None:
    """Cria as tabelas e insere dados de demonstração se a base estiver vazia."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        existing = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
        if existing > 0 or not seed_demo:
            return

        _seed_demo_data(conn)


def _seed_demo_data(conn: sqlite3.Connection) -> None:
    """Insere as credenciais de demo documentadas no README + exemplos da semana."""
    demo_users = [
        ("user-gerente", "Gerente Turno", "gerente@turno.com", hash_password("gerente123"), "gerente", "+351 910 000 001", 1),
        ("user-joao", "João Silva", "joao@turno.com", hash_password("func123"), "funcionario", "+351 912 345 678", 1),
        ("user-ana", "Ana Costa", "ana@turno.com", hash_password("func123"), "funcionario", "+351 913 456 789", 1),
        ("user-pedro", "Pedro Santos", "pedro@turno.com", hash_password("func123"), "funcionario", "+351 914 567 890", 1),
    ]
    conn.executemany(
        """
        INSERT INTO usuarios (id, nome, email, senha, tipo, telefone, ativo)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        demo_users,
    )

    today = date.today()
    monday = get_monday(today)
    ts = now_ms()

    sample_turnos = [
        ("turno-demo-1", "user-joao", (monday + timedelta(days=0)).isoformat(), "09:00", "17:00", "manha", "concluido", "Abertura do café"),
        ("turno-demo-2", "user-ana", (monday + timedelta(days=1)).isoformat(), "14:00", "22:00", "tarde", "concluido", "Atendimento balcão"),
        ("turno-demo-3", "user-pedro", (monday + timedelta(days=2)).isoformat(), "18:00", "01:00", "noite", "agendado", "Fecho do bar"),
        ("turno-demo-4", "user-joao", today.isoformat(), "09:00", "17:00", "manha", "agendado", "Turno de hoje"),
        ("turno-demo-5", "user-ana", (today + timedelta(days=1)).isoformat(), "14:00", "22:00", "tarde", "agendado", "Serviço de jantar"),
        ("turno-demo-6", "user-pedro", (today + timedelta(days=2)).isoformat(), "18:00", "23:30", "noite", "agendado", "Reforço noite"),
        ("turno-demo-7", "user-joao", (today + timedelta(days=3)).isoformat(), "09:00", "17:00", "manha", "agendado", "Preparação stock"),
        ("turno-demo-8", "user-ana", (today - timedelta(days=3)).isoformat(), "09:00", "17:00", "manha", "atraso", "Atraso de trânsito"),
    ]
    conn.executemany(
        """
        INSERT INTO turnos (id, funcionario_id, data, hora_inicio, hora_fim, tipo, status, observacoes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_turnos,
    )

    sample_horas = [
        ("horas-demo-1", "turno-demo-1", "user-joao", (monday + timedelta(days=0)).isoformat(), "09:00", "17:00", calcular_horas_decimal("09:00", "17:00"), 0),
        ("horas-demo-2", "turno-demo-2", "user-ana", (monday + timedelta(days=1)).isoformat(), "14:05", "22:00", calcular_horas_decimal("14:05", "22:00"), 5),
        ("horas-demo-3", "turno-demo-8", "user-ana", (today - timedelta(days=3)).isoformat(), "09:25", "17:00", calcular_horas_decimal("09:25", "17:00"), 25),
    ]
    conn.executemany(
        """
        INSERT INTO horas_trabalhadas (id, turno_id, funcionario_id, data, hora_entrada, hora_saida, total_horas, atraso_minutos)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_horas,
    )

    conn.execute(
        """
        INSERT INTO trocas (id, turno_id, solicitante_id, substituto_id, status, motivo, data_solicitacao, data_resposta)
        VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        ("troca-demo-1", "turno-demo-7", "user-joao", "user-pedro", "pendente", "Consulta médica marcada", ts - 3600 * 1000 * 2),
    )

    demo_notifs = [
        ("notif-demo-1", "user-gerente", "troca_solicitada", "Nova solicitação de troca de turno", 0, ts - 3600 * 1000 * 2, "troca-demo-1"),
        ("notif-demo-2", "user-joao", "turno_criado", f"Novo turno agendado para {today.strftime('%d/%m/%Y')} das 09:00 às 17:00", 0, ts - 3600 * 1000 * 5, "turno-demo-4"),
        ("notif-demo-3", "user-ana", "falta_marcada", "Atraso de 25 minutos registrado", 0, ts - 3600 * 1000 * 24, "turno-demo-8"),
    ]
    conn.executemany(
        """
        INSERT INTO notificacoes (id, usuario_id, tipo, mensagem, lida, data, referencia_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        demo_notifs,
    )
