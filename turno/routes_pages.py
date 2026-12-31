"""Rotas HTML server-side (login, dashboard gerente, dashboard funcionário e ações)."""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from turno import services
from turno.auth import clear_session_cookie, get_session_user_id, set_session_cookie
from turno.utils import get_monday, get_week_dates, parse_date
from turno.views import (
    render_dashboard_funcionario,
    render_dashboard_gerente,
    render_login_page,
)

router = APIRouter()


def _current_user(request: Request) -> dict | None:
    uid = get_session_user_id(request)
    if not uid:
        return None
    user = services.get_usuario_by_id(uid)
    if not user or not user.get("ativo"):
        return None
    return user


def _flash_from_query(request: Request) -> tuple[str, str] | None:
    msg = request.query_params.get("msg")
    err = request.query_params.get("err")
    if err:
        return ("error", err)
    if msg:
        return ("success", msg)
    return None


def _safe_return_url(raw: str | None, fallback: str) -> str:
    if raw and raw.startswith("/") and not raw.startswith("//"):
        return raw
    return fallback


# ---------------------------------------------------------------------------
# Autenticação / Login
# ---------------------------------------------------------------------------
@router.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    user = _current_user(request)
    if user:
        target = "/gerente" if user["tipo"] == "gerente" else "/funcionario"
        return RedirectResponse(url=target, status_code=303)
    return HTMLResponse(render_login_page())


@router.get("/login", response_class=HTMLResponse)
def login_page_alias(request: Request):
    return login_page(request)


@router.post("/login", response_class=HTMLResponse)
def login_submit(email: str = Form(...), senha: str = Form(...)):
    user = services.authenticate_user(email, senha)
    if not user:
        return HTMLResponse(
            render_login_page(error="Email ou senha incorretos", email_value=email),
            status_code=401,
        )
    target = "/gerente" if user["tipo"] == "gerente" else "/funcionario"
    response = RedirectResponse(url=target, status_code=303)
    set_session_cookie(response, user)
    return response


@router.post("/logout")
def logout_submit():
    response = RedirectResponse(url="/", status_code=303)
    clear_session_cookie(response)
    return response


# ---------------------------------------------------------------------------
# Notificações
# ---------------------------------------------------------------------------
@router.post("/notificacoes/{notif_id}/ler")
def mark_notification_read(
    request: Request,
    notif_id: str,
    return_url: str = Form("/"),
):
    user = _current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    services.marcar_notificacao_lida(notif_id, usuario_id=user["id"])
    fallback = "/gerente" if user["tipo"] == "gerente" else "/funcionario"
    return RedirectResponse(url=_safe_return_url(return_url, fallback), status_code=303)


@router.post("/notificacoes/ler-todas")
def mark_all_notifications_read(
    request: Request,
    return_url: str = Form("/"),
):
    user = _current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    services.marcar_todas_lidas(user["id"])
    fallback = "/gerente" if user["tipo"] == "gerente" else "/funcionario"
    return RedirectResponse(url=_safe_return_url(return_url, fallback), status_code=303)


# ---------------------------------------------------------------------------
# Dashboard do Gerente
# ---------------------------------------------------------------------------
@router.get("/gerente", response_class=HTMLResponse)
def dashboard_gerente(
    request: Request,
    page: str = Query("resumo"),
    week: str | None = Query(None),
    day: str | None = Query(None),
    data: str | None = Query(None),
    periodo: str = Query("semana"),
    funcionario_id: str = Query(""),
    notif: str | None = Query(None),
):
    user = _current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    if user["tipo"] != "gerente":
        return RedirectResponse(url="/funcionario", status_code=303)

    valid_pages = {"resumo", "turnos", "criar-turno", "trocas", "funcionarios", "relatorios"}
    active_page = page if page in valid_pages else "resumo"

    week_start = get_monday(parse_date(week, fallback=date.today()))
    week_dates = get_week_dates(week_start)
    turnos_semana = services.get_turnos(
        data_inicio=week_dates[0].isoformat(),
        data_fim=week_dates[6].isoformat(),
        order="ASC",
    )

    all_turnos = services.get_turnos()
    turnos_map = {t["id"]: t for t in all_turnos}
    usuarios_map = services.get_usuarios_map()
    funcionarios_ativos = services.get_funcionarios(apenas_ativos=True)
    funcionarios_todos = services.get_funcionarios(apenas_ativos=False)
    trocas = services.get_trocas()
    trocas_pendentes_count = sum(1 for tr in trocas if tr["status"] == "pendente")
    resumo = services.get_resumo_gerente()
    relatorio = services.get_relatorio_gerente(periodo=periodo, funcionario_id=funcionario_id or None)
    notificacoes = services.get_notificacoes(user["id"])
    notif_unread = sum(1 for n in notificacoes if not n.get("lida"))

    current_query = {"page": active_page}
    if active_page == "turnos" and week:
        current_query["week"] = week
    if active_page == "turnos" and day:
        current_query["day"] = day
    if active_page == "relatorios":
        current_query["periodo"] = periodo
        if funcionario_id:
            current_query["funcionario_id"] = funcionario_id

    default_turno_date = parse_date(data, fallback=date.today()).isoformat()

    html_doc = render_dashboard_gerente(
        user=user,
        page=active_page,
        resumo=resumo,
        trocas_pendentes_count=trocas_pendentes_count,
        usuarios_map=usuarios_map,
        funcionarios_ativos=funcionarios_ativos,
        funcionarios_todos=funcionarios_todos,
        week_start=week_start,
        turnos_semana=turnos_semana,
        selected_day=day if active_page == "turnos" else None,
        default_turno_date=default_turno_date,
        trocas=trocas,
        turnos_map=turnos_map,
        relatorio=relatorio,
        notificacoes=notificacoes,
        notif_unread=notif_unread,
        notif_modal_open=notif == "1",
        current_query=current_query,
        flash=_flash_from_query(request),
    )
    return HTMLResponse(html_doc)


@router.post("/gerente/turnos")
def gerente_criar_turno(
    request: Request,
    funcionario_id: str = Form(...),
    data: str = Form(...),
    hora_inicio: str = Form(...),
    hora_fim: str = Form(...),
    tipo: str = Form(...),
    observacoes: str = Form(""),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        services.create_turno(
            funcionario_id=funcionario_id,
            data=data,
            hora_inicio=hora_inicio,
            hora_fim=hora_fim,
            tipo=tipo,
            observacoes=observacoes,
        )
        q = urlencode({"page": "resumo", "msg": "Turno criado com sucesso!"})
        return RedirectResponse(url=f"/gerente?{q}", status_code=303)
    except ValueError as exc:
        q = urlencode({"page": "criar-turno", "err": str(exc)})
        return RedirectResponse(url=f"/gerente?{q}", status_code=303)


@router.post("/gerente/turnos/semana")
def gerente_criar_semana(
    request: Request,
    semana_inicio: str = Form(...),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        criados = services.create_turnos_semana(semana_inicio)
        week_str = get_monday(parse_date(semana_inicio)).isoformat()
        q = urlencode({"page": "turnos", "week": week_str, "msg": f"{len(criados)} turnos criados com sucesso!"})
        return RedirectResponse(url=f"/gerente?{q}", status_code=303)
    except ValueError as exc:
        q = urlencode({"page": "criar-turno", "err": str(exc)})
        return RedirectResponse(url=f"/gerente?{q}", status_code=303)


@router.post("/gerente/turnos/{turno_id}/falta")
def gerente_marcar_falta(
    request: Request,
    turno_id: str,
    week: str = Form(""),
    day: str = Form(""),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        services.marcar_falta(turno_id)
        params = {"page": "turnos", "msg": "Falta registada e funcionário notificado."}
    except ValueError as exc:
        params = {"page": "turnos", "err": str(exc)}
    if week:
        params["week"] = week
    if day:
        params["day"] = day
    return RedirectResponse(url="/gerente?" + urlencode(params), status_code=303)


@router.post("/gerente/turnos/{turno_id}/atraso")
def gerente_marcar_atraso(
    request: Request,
    turno_id: str,
    minutos_atraso: int = Form(...),
    week: str = Form(""),
    day: str = Form(""),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        services.marcar_atraso(turno_id, minutos_atraso)
        params = {"page": "turnos", "msg": f"Atraso de {minutos_atraso} minutos registado."}
    except ValueError as exc:
        params = {"page": "turnos", "err": str(exc)}
    if week:
        params["week"] = week
    if day:
        params["day"] = day
    return RedirectResponse(url="/gerente?" + urlencode(params), status_code=303)


@router.post("/gerente/turnos/{turno_id}/horas")
def gerente_registrar_horas(
    request: Request,
    turno_id: str,
    hora_entrada: str = Form(...),
    hora_saida: str = Form(...),
    week: str = Form(""),
    day: str = Form(""),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        result = services.registrar_horas(turno_id, hora_entrada, hora_saida)
        status = result["turno"]["status"]
        params = {"page": "turnos", "msg": f"Horas registadas (status: {status})."}
    except ValueError as exc:
        params = {"page": "turnos", "err": str(exc)}
    if week:
        params["week"] = week
    if day:
        params["day"] = day
    return RedirectResponse(url="/gerente?" + urlencode(params), status_code=303)


@router.post("/gerente/turnos/{turno_id}/excluir")
def gerente_excluir_turno(
    request: Request,
    turno_id: str,
    week: str = Form(""),
    day: str = Form(""),
):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    services.delete_turno(turno_id)
    params = {"page": "turnos", "msg": "Turno excluído com sucesso."}
    if week:
        params["week"] = week
    if day:
        params["day"] = day
    return RedirectResponse(url="/gerente?" + urlencode(params), status_code=303)


@router.post("/gerente/trocas/{troca_id}/aprovar")
def gerente_aprovar_troca(request: Request, troca_id: str):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        services.update_troca_status(troca_id, "aprovada")
        q = urlencode({"page": "trocas", "msg": "Troca aprovada com sucesso!"})
    except ValueError as exc:
        q = urlencode({"page": "trocas", "err": str(exc)})
    return RedirectResponse(url=f"/gerente?{q}", status_code=303)


@router.post("/gerente/trocas/{troca_id}/rejeitar")
def gerente_rejeitar_troca(request: Request, troca_id: str):
    user = _current_user(request)
    if not user or user["tipo"] != "gerente":
        return RedirectResponse(url="/", status_code=303)
    try:
        services.update_troca_status(troca_id, "rejeitada")
        q = urlencode({"page": "trocas", "msg": "Troca rejeitada."})
    except ValueError as exc:
        q = urlencode({"page": "trocas", "err": str(exc)})
    return RedirectResponse(url=f"/gerente?{q}", status_code=303)


# ---------------------------------------------------------------------------
# Dashboard do Funcionário
# ---------------------------------------------------------------------------
@router.get("/funcionario", response_class=HTMLResponse)
def dashboard_funcionario(
    request: Request,
    page: str = Query("meus-turnos"),
    week: str | None = Query(None),
    periodo: str = Query("mes"),
    notif: str | None = Query(None),
):
    user = _current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    if user["tipo"] == "gerente":
        return RedirectResponse(url="/gerente", status_code=303)

    valid_pages = {"meus-turnos", "solicitar-troca", "historico"}
    active_page = page if page in valid_pages else "meus-turnos"

    week_start = get_monday(parse_date(week, fallback=date.today()))
    week_dates = get_week_dates(week_start)
    turnos_semana = services.get_turnos(
        funcionario_id=user["id"],
        data_inicio=week_dates[0].isoformat(),
        data_fim=week_dates[6].isoformat(),
        order="ASC",
    )

    today = date.today()
    turnos_disponiveis = services.get_turnos(
        funcionario_id=user["id"],
        data_inicio=today.isoformat(),
        data_fim=(today + timedelta(days=31)).isoformat(),
        order="ASC",
    )
    colegas = [f for f in services.get_funcionarios(apenas_ativos=True) if f["id"] != user["id"]]
    minhas_trocas = services.get_trocas(solicitante_id=user["id"])

    # Corrige bug original: busca todos os turnos por ID para que trocas aprovadas não exibam "N/A"
    turnos_map = {t["id"]: t for t in services.get_turnos()}
    usuarios_map = services.get_usuarios_map()

    h_inicio, h_fim = services.get_periodo_bounds(periodo)
    historico_turnos = services.get_turnos(
        funcionario_id=user["id"],
        data_inicio=h_inicio,
        data_fim=h_fim,
        order="DESC",
    )
    historico_horas = services.get_horas_trabalhadas(
        funcionario_id=user["id"],
        data_inicio=h_inicio,
        data_fim=h_fim,
    )
    historico_horas_map = {h["turno_id"]: h for h in historico_horas}

    resumo = services.get_resumo_funcionario(user["id"])
    notificacoes = services.get_notificacoes(user["id"])
    notif_unread = sum(1 for n in notificacoes if not n.get("lida"))

    current_query = {"page": active_page}
    if active_page == "meus-turnos" and week:
        current_query["week"] = week
    if active_page == "historico":
        current_query["periodo"] = periodo

    html_doc = render_dashboard_funcionario(
        user=user,
        page=active_page,
        resumo=resumo,
        week_start=week_start,
        turnos_semana=turnos_semana,
        turnos_disponiveis=turnos_disponiveis,
        colegas=colegas,
        minhas_trocas=minhas_trocas,
        turnos_map=turnos_map,
        usuarios_map=usuarios_map,
        historico_periodo=periodo,
        historico_turnos=historico_turnos,
        historico_horas_map=historico_horas_map,
        notificacoes=notificacoes,
        notif_unread=notif_unread,
        notif_modal_open=notif == "1",
        current_query=current_query,
        flash=_flash_from_query(request),
    )
    return HTMLResponse(html_doc)


@router.post("/funcionario/trocas")
def funcionario_solicitar_troca(
    request: Request,
    turno_id: str = Form(...),
    substituto_id: str = Form(...),
    motivo: str = Form(...),
):
    user = _current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    try:
        services.create_troca(
            turno_id=turno_id,
            solicitante_id=user["id"],
            substituto_id=substituto_id,
            motivo=motivo,
        )
        q = urlencode({"page": "solicitar-troca", "msg": "Solicitação enviada com sucesso! Aguarde aprovação do gerente."})
    except ValueError as exc:
        q = urlencode({"page": "solicitar-troca", "err": str(exc)})
    return RedirectResponse(url=f"/funcionario?{q}", status_code=303)
