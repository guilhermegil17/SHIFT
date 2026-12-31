"""Serviços de negócio do Turno (port completo de api.js e faltas-atrasos.js)."""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from typing import Any

from turno.auth import sanitize_user, verify_password
from turno.database import db_session, row_to_dict
from turno.utils import (
    add_minutes_to_time,
    calcular_atraso_minutos,
    calcular_horas_decimal,
    format_date,
    format_time,
    get_week_dates,
    month_bounds,
    now_ms,
    parse_date,
    subtract_months,
)


def _gen_id(prefix: str) -> str:
    return f"{prefix}-{now_ms()}-{secrets.token_hex(3)}"


# ---------------------------------------------------------------------------
# Autenticação e Usuários
# ---------------------------------------------------------------------------
def authenticate_user(email: str, senha: str) -> dict[str, Any] | None:
    normalized_email = (email or "").strip().lower()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM usuarios WHERE lower(email) = ? AND ativo = 1",
            (normalized_email,),
        ).fetchone()
    user = row_to_dict(row, bool_fields=("ativo",))
    if not user or not verify_password(senha, user["senha"]):
        return None
    return sanitize_user(user)


def get_usuarios(include_inactive: bool = True) -> list[dict[str, Any]]:
    query = "SELECT id, nome, email, tipo, telefone, ativo FROM usuarios"
    if not include_inactive:
        query += " WHERE ativo = 1"
    query += " ORDER BY nome ASC"
    with db_session() as conn:
        rows = conn.execute(query).fetchall()
    return [row_to_dict(r, bool_fields=("ativo",)) for r in rows if r is not None]


def get_usuario_by_id(usuario_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, nome, email, tipo, telefone, ativo FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
    return row_to_dict(row, bool_fields=("ativo",))


def get_funcionarios(apenas_ativos: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT id, nome, email, tipo, telefone, ativo FROM usuarios WHERE tipo = 'funcionario'"
    if apenas_ativos:
        sql += " AND ativo = 1"
    sql += " ORDER BY nome ASC"
    with db_session() as conn:
        rows = conn.execute(sql).fetchall()
    return [row_to_dict(r, bool_fields=("ativo",)) for r in rows if r is not None]


def get_usuarios_map() -> dict[str, dict[str, Any]]:
    return {u["id"]: u for u in get_usuarios()}


# ---------------------------------------------------------------------------
# Notificações
# ---------------------------------------------------------------------------
def get_notificacoes(usuario_id: str) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM notificacoes
            WHERE usuario_id = ?
            ORDER BY data DESC
            LIMIT 100
            """,
            (usuario_id,),
        ).fetchall()
    return [row_to_dict(r, bool_fields=("lida",)) for r in rows if r is not None]


def count_notificacoes_nao_lidas(usuario_id: str) -> int:
    with db_session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM notificacoes WHERE usuario_id = ? AND lida = 0",
            (usuario_id,),
        ).fetchone()
    return int(row[0]) if row else 0


def create_notificacao(
    usuario_id: str,
    tipo: str,
    mensagem: str,
    referencia_id: str = "",
) -> dict[str, Any]:
    notif_id = _gen_id("notif")
    ts = now_ms()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO notificacoes (id, usuario_id, tipo, mensagem, lida, data, referencia_id)
            VALUES (?, ?, ?, ?, 0, ?, ?)
            """,
            (notif_id, usuario_id, tipo, mensagem, ts, referencia_id),
        )
        row = conn.execute("SELECT * FROM notificacoes WHERE id = ?", (notif_id,)).fetchone()
    return row_to_dict(row, bool_fields=("lida",))  # type: ignore[return-value]


def marcar_notificacao_lida(notif_id: str, usuario_id: str | None = None) -> bool:
    with db_session() as conn:
        if usuario_id is not None:
            cur = conn.execute(
                "UPDATE notificacoes SET lida = 1 WHERE id = ? AND usuario_id = ?",
                (notif_id, usuario_id),
            )
        else:
            cur = conn.execute(
                "UPDATE notificacoes SET lida = 1 WHERE id = ?",
                (notif_id,),
            )
    return cur.rowcount > 0


def marcar_todas_lidas(usuario_id: str) -> int:
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE notificacoes SET lida = 1 WHERE usuario_id = ? AND lida = 0",
            (usuario_id,),
        )
    return cur.rowcount


# ---------------------------------------------------------------------------
# Turnos
# ---------------------------------------------------------------------------
def get_turnos(
    funcionario_id: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    status: str | None = None,
    order: str = "DESC",
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if funcionario_id:
        clauses.append("funcionario_id = ?")
        params.append(funcionario_id)
    if data_inicio:
        clauses.append("data >= ?")
        params.append(data_inicio)
    if data_fim:
        clauses.append("data <= ?")
        params.append(data_fim)
    if status:
        clauses.append("status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    direction = "ASC" if order.upper() == "ASC" else "DESC"
    sql = f"SELECT * FROM turnos {where_sql} ORDER BY data {direction}, hora_inicio ASC LIMIT 1000"

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(r) for r in rows if r is not None]


def get_turno_by_id(turno_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM turnos WHERE id = ?", (turno_id,)).fetchone()
    return row_to_dict(row)


def create_turno(
    funcionario_id: str,
    data: str,
    hora_inicio: str,
    hora_fim: str,
    tipo: str,
    observacoes: str = "",
) -> dict[str, Any]:
    if not get_usuario_by_id(funcionario_id):
        raise ValueError("Funcionário não encontrado.")
    if tipo not in ("manha", "tarde", "noite"):
        raise ValueError("Tipo de turno inválido.")

    turno_id = _gen_id("turno")
    hi = format_time(hora_inicio)
    hf = format_time(hora_fim)
    obs = (observacoes or "").strip()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO turnos (id, funcionario_id, data, hora_inicio, hora_fim, tipo, status, observacoes)
            VALUES (?, ?, ?, ?, ?, ?, 'agendado', ?)
            """,
            (turno_id, funcionario_id, data, hi, hf, tipo, obs),
        )
        row = conn.execute("SELECT * FROM turnos WHERE id = ?", (turno_id,)).fetchone()

    create_notificacao(
        usuario_id=funcionario_id,
        tipo="turno_criado",
        mensagem=f"Novo turno agendado para {format_date(data)} das {hi} às {hf}",
        referencia_id=turno_id,
    )
    return row_to_dict(row)  # type: ignore[return-value]


def create_turnos_semana(semana_inicio: str) -> list[dict[str, Any]]:
    """Criação rápida semanal: segunda a sexta, 09:00-17:00, distribuição round-robin."""
    funcionarios = get_funcionarios(apenas_ativos=True)
    if not funcionarios:
        raise ValueError("Nenhum funcionário ativo cadastrado!")

    start_date = parse_date(semana_inicio)
    week_dates = get_week_dates(start_date)
    criados: list[dict[str, Any]] = []

    for i in range(5):  # Segunda a Sexta
        func = funcionarios[i % len(funcionarios)]
        turno = create_turno(
            funcionario_id=func["id"],
            data=week_dates[i].isoformat(),
            hora_inicio="09:00",
            hora_fim="17:00",
            tipo="manha",
            observacoes="Criado automaticamente",
        )
        criados.append(turno)

    return criados


def update_turno(turno_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {"funcionario_id", "data", "hora_inicio", "hora_fim", "tipo", "status", "observacoes"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_turno_by_id(turno_id)

    if "hora_inicio" in updates:
        updates["hora_inicio"] = format_time(updates["hora_inicio"])
    if "hora_fim" in updates:
        updates["hora_fim"] = format_time(updates["hora_fim"])

    set_sql = ", ".join(f"{col} = ?" for col in updates)
    params = [*updates.values(), turno_id]

    with db_session() as conn:
        cur = conn.execute(f"UPDATE turnos SET {set_sql} WHERE id = ?", params)
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM turnos WHERE id = ?", (turno_id,)).fetchone()
    return row_to_dict(row)


def delete_turno(turno_id: str) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM turnos WHERE id = ?", (turno_id,))
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Trocas de Turno
# ---------------------------------------------------------------------------
def get_trocas(
    status: str | None = None,
    solicitante_id: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if status:
        clauses.append("status = ?")
        params.append(status)
    if solicitante_id:
        clauses.append("solicitante_id = ?")
        params.append(solicitante_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM trocas {where_sql} ORDER BY data_solicitacao DESC LIMIT 1000"

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(r) for r in rows if r is not None]


def get_troca_by_id(troca_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM trocas WHERE id = ?", (troca_id,)).fetchone()
    return row_to_dict(row)


def create_troca(
    turno_id: str,
    solicitante_id: str,
    substituto_id: str,
    motivo: str,
) -> dict[str, Any]:
    turno = get_turno_by_id(turno_id)
    if not turno:
        raise ValueError("Turno não encontrado.")
    if turno["funcionario_id"] != solicitante_id:
        raise ValueError("Só pode solicitar troca de um turno que lhe pertence.")
    if solicitante_id == substituto_id:
        raise ValueError("O substituto deve ser outro colega.")
    if not get_usuario_by_id(substituto_id):
        raise ValueError("Colega substituto não encontrado.")
    motivo_limpo = (motivo or "").strip()
    if not motivo_limpo:
        raise ValueError("Indique o motivo da troca.")

    troca_id = _gen_id("troca")
    ts = now_ms()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO trocas (id, turno_id, solicitante_id, substituto_id, status, motivo, data_solicitacao, data_resposta)
            VALUES (?, ?, ?, ?, 'pendente', ?, ?, NULL)
            """,
            (troca_id, turno_id, solicitante_id, substituto_id, motivo_limpo, ts),
        )
        row = conn.execute("SELECT * FROM trocas WHERE id = ?", (troca_id,)).fetchone()

    # Notificar gerentes ativos
    gerentes = [u for u in get_usuarios(include_inactive=False) if u["tipo"] == "gerente"]
    for gerente in gerentes:
        create_notificacao(
            usuario_id=gerente["id"],
            tipo="troca_solicitada",
            mensagem="Nova solicitação de troca de turno",
            referencia_id=troca_id,
        )

    return row_to_dict(row)  # type: ignore[return-value]


def update_troca_status(troca_id: str, status: str) -> dict[str, Any]:
    if status not in ("pendente", "aprovada", "rejeitada"):
        raise ValueError("Status de troca inválido.")

    troca = get_troca_by_id(troca_id)
    if not troca:
        raise ValueError("Solicitação de troca não encontrada.")
    if troca["status"] != "pendente" and status in ("aprovada", "rejeitada"):
        raise ValueError("Esta solicitação já foi processada.")

    ts = now_ms()
    with db_session() as conn:
        conn.execute(
            "UPDATE trocas SET status = ?, data_resposta = ? WHERE id = ?",
            (status, ts, troca_id),
        )
        row = conn.execute("SELECT * FROM trocas WHERE id = ?", (troca_id,)).fetchone()

    if status == "aprovada":
        update_turno(troca["turno_id"], funcionario_id=troca["substituto_id"])
        create_notificacao(
            usuario_id=troca["solicitante_id"],
            tipo="troca_aprovada",
            mensagem="Sua solicitação de troca de turno foi aprovada!",
            referencia_id=troca_id,
        )
        create_notificacao(
            usuario_id=troca["substituto_id"],
            tipo="turno_alterado",
            mensagem="Você foi alocado para um novo turno",
            referencia_id=troca["turno_id"],
        )
    elif status == "rejeitada":
        create_notificacao(
            usuario_id=troca["solicitante_id"],
            tipo="troca_rejeitada",
            mensagem="Sua solicitação de troca de turno foi rejeitada",
            referencia_id=troca_id,
        )

    return row_to_dict(row)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Horas Trabalhadas
# ---------------------------------------------------------------------------
def get_horas_trabalhadas(
    funcionario_id: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if funcionario_id:
        clauses.append("funcionario_id = ?")
        params.append(funcionario_id)
    if data_inicio:
        clauses.append("data >= ?")
        params.append(data_inicio)
    if data_fim:
        clauses.append("data <= ?")
        params.append(data_fim)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM horas_trabalhadas {where_sql} ORDER BY data DESC LIMIT 1000"

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(r) for r in rows if r is not None]


def create_horas_trabalhadas(
    turno_id: str,
    funcionario_id: str,
    data: str,
    hora_entrada: str,
    hora_saida: str,
    total_horas: float | None = None,
    atraso_minutos: int = 0,
) -> dict[str, Any]:
    he = format_time(hora_entrada)
    hs = format_time(hora_saida)
    total = total_horas if total_horas is not None else calcular_horas_decimal(he, hs)
    horas_id = _gen_id("horas")

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO horas_trabalhadas
                (id, turno_id, funcionario_id, data, hora_entrada, hora_saida, total_horas, atraso_minutos)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (horas_id, turno_id, funcionario_id, data, he, hs, total, int(atraso_minutos)),
        )
        row = conn.execute("SELECT * FROM horas_trabalhadas WHERE id = ?", (horas_id,)).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Faltas e Atrasos (port completo de js/faltas-atrasos.js)
# ---------------------------------------------------------------------------
def marcar_falta(turno_id: str) -> dict[str, Any]:
    turno = get_turno_by_id(turno_id)
    if not turno:
        raise ValueError("Turno não encontrado.")

    updated = update_turno(turno_id, status="falta")
    create_notificacao(
        usuario_id=turno["funcionario_id"],
        tipo="falta_marcada",
        mensagem=f"Falta registrada no turno de {format_date(turno['data'])}",
        referencia_id=turno_id,
    )
    return updated  # type: ignore[return-value]


def marcar_atraso(turno_id: str, minutos_atraso: int) -> dict[str, Any]:
    turno = get_turno_by_id(turno_id)
    if not turno:
        raise ValueError("Turno não encontrado.")
    if minutos_atraso <= 0:
        raise ValueError("Os minutos de atraso devem ser maiores que zero.")

    updated = update_turno(turno_id, status="atraso")
    hora_entrada_real = add_minutes_to_time(turno["hora_inicio"], minutos_atraso)
    total_horas = calcular_horas_decimal(hora_entrada_real, turno["hora_fim"])

    registro = create_horas_trabalhadas(
        turno_id=turno_id,
        funcionario_id=turno["funcionario_id"],
        data=turno["data"],
        hora_entrada=hora_entrada_real,
        hora_saida=turno["hora_fim"],
        total_horas=total_horas,
        atraso_minutos=minutos_atraso,
    )
    create_notificacao(
        usuario_id=turno["funcionario_id"],
        tipo="falta_marcada",
        mensagem=f"Atraso de {minutos_atraso} minutos registrado no turno de {format_date(turno['data'])}",
        referencia_id=turno_id,
    )
    return {"turno": updated, "horas": registro}


def registrar_horas(turno_id: str, hora_entrada: str, hora_saida: str) -> dict[str, Any]:
    turno = get_turno_by_id(turno_id)
    if not turno:
        raise ValueError("Turno não encontrado.")

    he = format_time(hora_entrada)
    hs = format_time(hora_saida)
    atraso = calcular_atraso_minutos(turno["hora_inicio"], he)
    total_horas = calcular_horas_decimal(he, hs)

    registro = create_horas_trabalhadas(
        turno_id=turno_id,
        funcionario_id=turno["funcionario_id"],
        data=turno["data"],
        hora_entrada=he,
        hora_saida=hs,
        total_horas=total_horas,
        atraso_minutos=atraso,
    )

    novo_status = "atraso" if atraso > 15 else "concluido"
    updated = update_turno(turno_id, status=novo_status)
    return {"turno": updated, "horas": registro}


def gerar_relatorio_faltas(
    funcionario_id: str | None,
    data_inicio: str,
    data_fim: str,
) -> dict[str, Any]:
    turnos = get_turnos(
        funcionario_id=funcionario_id or None,
        data_inicio=data_inicio,
        data_fim=data_fim,
        status="falta",
    )
    return {"total": len(turnos), "turnos": turnos}


def gerar_relatorio_atrasos(
    funcionario_id: str | None,
    data_inicio: str,
    data_fim: str,
) -> dict[str, Any]:
    horas = get_horas_trabalhadas(
        funcionario_id=funcionario_id or None,
        data_inicio=data_inicio,
        data_fim=data_fim,
    )
    atrasos = [h for h in horas if (h.get("atraso_minutos") or 0) > 0]
    total_minutos = sum(int(h["atraso_minutos"]) for h in atrasos)
    media_minutos = round(total_minutos / len(atrasos)) if atrasos else 0
    return {
        "total": len(atrasos),
        "totalMinutos": total_minutos,
        "mediaMinutos": media_minutos,
        "registros": atrasos,
    }


# ---------------------------------------------------------------------------
# Estatísticas e Relatórios dos Dashboards
# ---------------------------------------------------------------------------
def get_periodo_bounds(periodo: str, today: date | None = None) -> tuple[str, str]:
    ref = today if today is not None else date.today()
    if periodo == "semana":
        week = get_week_dates(ref)
        return week[0].isoformat(), week[6].isoformat()
    if periodo == "trimestre":
        return subtract_months(ref, 3).isoformat(), ref.isoformat()
    if periodo == "ano":
        return date(ref.year, 1, 1).isoformat(), ref.isoformat()
    # default: mes
    first_day, last_day = month_bounds(ref)
    return first_day.isoformat(), last_day.isoformat()


def get_resumo_gerente() -> dict[str, Any]:
    today = date.today()
    week = get_week_dates(today)
    first_day, last_day = month_bounds(today)

    funcionarios = get_funcionarios(apenas_ativos=True)
    turnos_semana = get_turnos(data_inicio=week[0].isoformat(), data_fim=week[6].isoformat())
    trocas_pendentes = get_trocas(status="pendente")
    faltas_mes = get_turnos(data_inicio=first_day.isoformat(), data_fim=last_day.isoformat(), status="falta")
    proximos_turnos = get_turnos(
        data_inicio=today.isoformat(),
        data_fim=(today + timedelta(days=7)).isoformat(),
        order="ASC",
    )[:10]

    return {
        "stat_turnos_semanais": len(turnos_semana),
        "stat_pedidos_pendentes": len(trocas_pendentes),
        "stat_funcionarios": len(funcionarios),
        "stat_faltas": len(faltas_mes),
        "proximos_turnos": proximos_turnos,
    }


def get_relatorio_gerente(periodo: str = "semana", funcionario_id: str | None = None) -> dict[str, Any]:
    data_inicio, data_fim = get_periodo_bounds(periodo)
    func_filter = funcionario_id or None

    turnos = get_turnos(funcionario_id=func_filter, data_inicio=data_inicio, data_fim=data_fim)
    horas = get_horas_trabalhadas(funcionario_id=func_filter, data_inicio=data_inicio, data_fim=data_fim)
    rel_faltas = gerar_relatorio_faltas(func_filter, data_inicio, data_fim)
    rel_atrasos = gerar_relatorio_atrasos(func_filter, data_inicio, data_fim)

    return {
        "periodo": periodo,
        "funcionario_id": func_filter or "",
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "total_horas": round(sum(float(h.get("total_horas") or 0) for h in horas), 2),
        "turnos_concluidos": sum(1 for t in turnos if t["status"] == "concluido"),
        "faltas": sum(1 for t in turnos if t["status"] == "falta"),
        "atrasos": sum(1 for t in turnos if t["status"] == "atraso"),
        "relatorio_faltas": rel_faltas,
        "relatorio_atrasos": rel_atrasos,
    }


def get_resumo_funcionario(funcionario_id: str) -> dict[str, Any]:
    today = date.today()
    week = get_week_dates(today)
    first_day, last_day = month_bounds(today)

    turnos_semana = get_turnos(
        funcionario_id=funcionario_id,
        data_inicio=week[0].isoformat(),
        data_fim=week[6].isoformat(),
    )
    proximos_turnos = get_turnos(
        funcionario_id=funcionario_id,
        data_inicio=today.isoformat(),
        data_fim=(today + timedelta(days=7)).isoformat(),
        order="ASC",
    )
    horas_mes = get_horas_trabalhadas(
        funcionario_id=funcionario_id,
        data_inicio=first_day.isoformat(),
        data_fim=last_day.isoformat(),
    )
    trocas_pendentes = get_trocas(solicitante_id=funcionario_id, status="pendente")

    return {
        "stat_turnos_semanais": len(turnos_semana),
        "stat_horas_mes": round(sum(float(h.get("total_horas") or 0) for h in horas_mes), 2),
        "stat_trocas_pendentes": len(trocas_pendentes),
        "proximo_turno": proximos_turnos[0] if proximos_turnos else None,
        "proximos_turnos": proximos_turnos[:10],
    }
