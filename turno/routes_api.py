"""API REST em JSON (/api/*) com autenticação por cookie de sessão."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from turno import services
from turno.auth import clear_session_cookie, get_session_user_id, set_session_cookie
from turno.models import (
    HorasTrabalhadasCreate,
    LoginRequest,
    MarcarAtrasoRequest,
    NotificacaoCreate,
    NotificacaoUpdate,
    RegistrarHorasRequest,
    TrocaCreate,
    TrocaUpdate,
    TurnoCreate,
    TurnoSemanaCreate,
    TurnoUpdate,
)

router = APIRouter(prefix="/api", tags=["API"])


def require_auth(request: Request) -> dict:
    uid = get_session_user_id(request)
    if not uid:
        raise HTTPException(status_code=401, detail="Não autenticado")
    user = services.get_usuario_by_id(uid)
    if not user or not user.get("ativo"):
        raise HTTPException(status_code=401, detail="Sessão inválida")
    return user


def require_manager(user: dict = Depends(require_auth)) -> dict:
    if user["tipo"] != "gerente":
        raise HTTPException(status_code=403, detail="Acesso restrito a gerentes")
    return user


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
@router.post("/auth/login")
def api_login(payload: LoginRequest, response: Response):
    user = services.authenticate_user(payload.email, payload.senha)
    if not user:
        raise HTTPException(status_code=401, detail="Email ou senha incorretos")
    set_session_cookie(response, user)
    return {"user": user}


@router.post("/auth/logout")
def api_logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/auth/me")
def api_me(user: dict = Depends(require_auth)):
    return {"user": user}


# ---------------------------------------------------------------------------
# Usuários
# ---------------------------------------------------------------------------
@router.get("/usuarios")
def api_list_usuarios(
    tipo: str | None = Query(None),
    apenas_ativos: bool = Query(False),
    _user: dict = Depends(require_auth),
):
    data = services.get_usuarios(include_inactive=not apenas_ativos)
    if tipo:
        data = [u for u in data if u["tipo"] == tipo]
    return {"data": data}


@router.get("/usuarios/{usuario_id}")
def api_get_usuario(usuario_id: str, _user: dict = Depends(require_auth)):
    u = services.get_usuario_by_id(usuario_id)
    if not u:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    return u


# ---------------------------------------------------------------------------
# Turnos
# ---------------------------------------------------------------------------
@router.get("/turnos")
def api_list_turnos(
    funcionario_id: str | None = Query(None),
    data_inicio: str | None = Query(None),
    data_fim: str | None = Query(None),
    status: str | None = Query(None),
    _user: dict = Depends(require_auth),
):
    data = services.get_turnos(
        funcionario_id=funcionario_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        status=status,
    )
    return {"data": data}


@router.get("/turnos/{turno_id}")
def api_get_turno(turno_id: str, _user: dict = Depends(require_auth)):
    turno = services.get_turno_by_id(turno_id)
    if not turno:
        raise HTTPException(status_code=404, detail="Turno não encontrado")
    return turno


@router.post("/turnos", status_code=201)
def api_create_turno(payload: TurnoCreate, _manager: dict = Depends(require_manager)):
    try:
        return services.create_turno(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/turnos/semana", status_code=201)
def api_create_turnos_semana(payload: TurnoSemanaCreate, _manager: dict = Depends(require_manager)):
    try:
        criados = services.create_turnos_semana(payload.semana_inicio)
        return {"count": len(criados), "data": criados}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/turnos/{turno_id}")
def api_update_turno(turno_id: str, payload: TurnoUpdate, _manager: dict = Depends(require_manager)):
    updated = services.update_turno(turno_id, **payload.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Turno não encontrado")
    return updated


@router.delete("/turnos/{turno_id}", status_code=204)
def api_delete_turno(turno_id: str, _manager: dict = Depends(require_manager)):
    if not services.delete_turno(turno_id):
        raise HTTPException(status_code=404, detail="Turno não encontrado")
    return Response(status_code=204)


@router.post("/turnos/{turno_id}/falta")
def api_marcar_falta(turno_id: str, _manager: dict = Depends(require_manager)):
    try:
        return services.marcar_falta(turno_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/turnos/{turno_id}/atraso")
def api_marcar_atraso(
    turno_id: str,
    payload: MarcarAtrasoRequest,
    _manager: dict = Depends(require_manager),
):
    try:
        return services.marcar_atraso(turno_id, payload.minutos_atraso)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/turnos/{turno_id}/horas")
def api_registrar_horas(
    turno_id: str,
    payload: RegistrarHorasRequest,
    _manager: dict = Depends(require_manager),
):
    try:
        return services.registrar_horas(turno_id, payload.hora_entrada, payload.hora_saida)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Trocas
# ---------------------------------------------------------------------------
@router.get("/trocas")
def api_list_trocas(
    status: str | None = Query(None),
    solicitante_id: str | None = Query(None),
    user: dict = Depends(require_auth),
):
    # Funcionário só vê as próprias solicitações
    effective_solicitante = solicitante_id if user["tipo"] == "gerente" else user["id"]
    return {"data": services.get_trocas(status=status, solicitante_id=effective_solicitante)}


@router.get("/trocas/{troca_id}")
def api_get_troca(troca_id: str, user: dict = Depends(require_auth)):
    troca = services.get_troca_by_id(troca_id)
    if not troca:
        raise HTTPException(status_code=404, detail="Troca não encontrada")
    if user["tipo"] != "gerente" and user["id"] not in (troca["solicitante_id"], troca["substituto_id"]):
        raise HTTPException(status_code=403, detail="Sem permissão")
    return troca


@router.post("/trocas", status_code=201)
def api_create_troca(payload: TrocaCreate, user: dict = Depends(require_auth)):
    solicitante = payload.solicitante_id if user["tipo"] == "gerente" and payload.solicitante_id else user["id"]
    try:
        return services.create_troca(
            turno_id=payload.turno_id,
            solicitante_id=solicitante,
            substituto_id=payload.substituto_id,
            motivo=payload.motivo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/trocas/{troca_id}")
def api_update_troca(troca_id: str, payload: TrocaUpdate, _manager: dict = Depends(require_manager)):
    try:
        return services.update_troca_status(troca_id, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Notificações
# ---------------------------------------------------------------------------
@router.get("/notificacoes")
def api_list_notificacoes(user: dict = Depends(require_auth)):
    return {"data": services.get_notificacoes(user["id"])}


@router.post("/notificacoes", status_code=201)
def api_create_notificacao(payload: NotificacaoCreate, _manager: dict = Depends(require_manager)):
    return services.create_notificacao(**payload.model_dump())


@router.patch("/notificacoes/{notif_id}")
def api_update_notificacao(notif_id: str, payload: NotificacaoUpdate, user: dict = Depends(require_auth)):
    if payload.lida:
        ok = services.marcar_notificacao_lida(notif_id, usuario_id=user["id"])
        if not ok:
            raise HTTPException(status_code=404, detail="Notificação não encontrada")
    return {"ok": True}


@router.post("/notificacoes/ler-todas")
def api_ler_todas_notificacoes(user: dict = Depends(require_auth)):
    count = services.marcar_todas_lidas(user["id"])
    return {"updated": count}


# ---------------------------------------------------------------------------
# Horas Trabalhadas e Relatórios
# ---------------------------------------------------------------------------
@router.get("/horas-trabalhadas")
def api_list_horas(
    funcionario_id: str | None = Query(None),
    data_inicio: str | None = Query(None),
    data_fim: str | None = Query(None),
    user: dict = Depends(require_auth),
):
    effective_func = funcionario_id if user["tipo"] == "gerente" else user["id"]
    return {
        "data": services.get_horas_trabalhadas(
            funcionario_id=effective_func,
            data_inicio=data_inicio,
            data_fim=data_fim,
        )
    }


@router.post("/horas-trabalhadas", status_code=201)
def api_create_horas(payload: HorasTrabalhadasCreate, _manager: dict = Depends(require_manager)):
    return services.create_horas_trabalhadas(**payload.model_dump())


@router.get("/relatorios")
def api_relatorios(
    periodo: str = Query("semana"),
    funcionario_id: str | None = Query(None),
    _manager: dict = Depends(require_manager),
):
    return services.get_relatorio_gerente(periodo=periodo, funcionario_id=funcionario_id)


@router.get("/relatorios/faltas")
def api_relatorio_faltas(
    data_inicio: str = Query(...),
    data_fim: str = Query(...),
    funcionario_id: str | None = Query(None),
    _manager: dict = Depends(require_manager),
):
    return services.gerar_relatorio_faltas(funcionario_id, data_inicio, data_fim)


@router.get("/relatorios/atrasos")
def api_relatorio_atrasos(
    data_inicio: str = Query(...),
    data_fim: str = Query(...),
    funcionario_id: str | None = Query(None),
    _manager: dict = Depends(require_manager),
):
    return services.gerar_relatorio_atrasos(funcionario_id, data_inicio, data_fim)
