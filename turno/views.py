"""Renderização HTML server-side em Python (sem dependência de JS no cliente)."""

from __future__ import annotations

import html
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from turno.utils import (
    DAY_NAMES_PT,
    calcular_horas,
    format_date,
    format_datetime,
    format_hours_value,
    format_month_year,
    get_week_dates,
    time_ago,
)

NOTIFICATION_ICON_MAP = {
    "turno_criado": ("fa-calendar-plus", "blue"),
    "troca_solicitada": ("fa-exchange-alt", "yellow"),
    "troca_aprovada": ("fa-check-circle", "green"),
    "troca_rejeitada": ("fa-times-circle", "red"),
    "turno_alterado": ("fa-edit", "blue"),
    "falta_marcada": ("fa-exclamation-triangle", "red"),
}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _page_shell(title: str, body_class: str, content: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{esc(title)}</title>
    <link rel="stylesheet" href="/static/style.css">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.4.0/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
</head>
<body class="{esc(body_class)}">
{content}
</body>
</html>"""


def _render_flash(flash: tuple[str, str] | None) -> str:
    if not flash:
        return ""
    kind, msg = flash
    icon = "fa-check-circle" if kind == "success" else "fa-exclamation-circle"
    return f"""
    <div class="flash-message flash-{esc(kind)}">
        <i class="fas {icon}"></i>
        <span>{esc(msg)}</span>
    </div>"""


def _render_notifications_modal(
    is_open: bool,
    notificacoes: list[dict[str, Any]],
    close_url: str,
    return_url: str,
) -> str:
    if not is_open:
        return ""

    unread_count = sum(1 for n in notificacoes if not n.get("lida"))
    mark_all_btn = ""
    if unread_count > 0:
        mark_all_btn = f"""
        <form method="post" action="/notificacoes/ler-todas" style="margin: 0;">
            <input type="hidden" name="return_url" value="{esc(return_url)}">
            <button type="submit" class="btn-secondary btn-small">
                <i class="fas fa-check-double"></i> Marcar todas como lidas
            </button>
        </form>"""

    if not notificacoes:
        items_html = """
        <div class="empty-state">
            <i class="fas fa-bell"></i>
            <p>Nenhuma notificação</p>
        </div>"""
    else:
        chunks = []
        for n in notificacoes:
            icon, color = NOTIFICATION_ICON_MAP.get(n.get("tipo", ""), ("fa-bell", "blue"))
            unread_cls = "unread" if not n.get("lida") else ""
            mark_btn = ""
            if not n.get("lida"):
                mark_btn = f"""
                <form method="post" action="/notificacoes/{esc(n['id'])}/ler" style="margin-top: 6px;">
                    <input type="hidden" name="return_url" value="{esc(return_url)}">
                    <button type="submit" class="btn-link">Marcar como lida</button>
                </form>"""
            chunks.append(
                f"""
                <div class="notification-item {unread_cls}">
                    <div class="notification-header">
                        <div class="notification-icon stat-icon {esc(color)}">
                            <i class="fas {esc(icon)}"></i>
                        </div>
                        <div class="notification-content">
                            <div class="notification-text">{esc(n.get('mensagem', ''))}</div>
                            <div class="notification-time">{esc(time_ago(n.get('data')))}</div>
                            {mark_btn}
                        </div>
                    </div>
                </div>"""
            )
        items_html = "\n".join(chunks)

    return f"""
    <div id="notificationsModal" class="modal active">
        <a href="{esc(close_url)}" class="modal-backdrop" aria-label="Fechar"></a>
        <div class="modal-content modal-content-elevated">
            <div class="modal-header">
                <h3 class="modal-title">Notificações</h3>
                <div style="display: flex; align-items: center; gap: 12px;">
                    {mark_all_btn}
                    <a href="{esc(close_url)}" class="modal-close" aria-label="Fechar">
                        <i class="fas fa-times"></i>
                    </a>
                </div>
            </div>
            <div class="modal-body" style="padding: 0; max-height: 500px; overflow-y: auto;">
                {items_html}
            </div>
        </div>
    </div>"""


def _render_dashboard_layout(
    *,
    title: str,
    user: dict[str, Any],
    role_label: str,
    role_badge_cls: str,
    nav_items: list[dict[str, Any]],
    page_title: str,
    content_html: str,
    notif_unread: int,
    notif_open_url: str,
    notif_close_url: str,
    notif_modal_open: bool,
    notificacoes: list[dict[str, Any]],
    flash: tuple[str, str] | None = None,
    extra_modal_html: str = "",
) -> str:
    avatar = (user.get("nome") or "U")[0].upper()
    nav_html = []
    for item in nav_items:
        active_cls = "active" if item.get("active") else ""
        badge_html = ""
        if item.get("badge"):
            badge_html = f'<span class="nav-badge">{esc(item["badge"])}</span>'
        nav_html.append(
            f"""
            <a href="{esc(item['href'])}" class="nav-item {active_cls}">
                <i class="fas {esc(item['icon'])}"></i>
                <span>{esc(item['label'])}</span>
                {badge_html}
            </a>"""
        )

    badge_top = (
        f'<span class="notification-badge">{notif_unread}</span>' if notif_unread > 0 else ""
    )
    notif_modal = _render_notifications_modal(
        is_open=notif_modal_open,
        notificacoes=notificacoes,
        close_url=notif_close_url,
        return_url=notif_open_url,
    )

    body = f"""
    <div class="dashboard">
        <aside class="sidebar">
            <div class="sidebar-header">
                <i class="fas fa-clock logo-icon"></i>
                <h2>Turno</h2>
            </div>

            <div class="user-info">
                <div class="user-avatar">{esc(avatar)}</div>
                <div class="user-name">{esc(user.get('nome', ''))}</div>
                <div class="user-role">
                    <span class="badge {esc(role_badge_cls)}">{esc(role_label)}</span>
                </div>
            </div>

            <nav class="nav-menu">
                {"".join(nav_html)}
            </nav>

            <div class="sidebar-footer">
                <form method="post" action="/logout">
                    <button type="submit" class="btn-secondary btn-block">
                        <i class="fas fa-sign-out-alt"></i> Sair
                    </button>
                </form>
            </div>
        </aside>

        <main class="main-content">
            <div class="top-bar">
                <h1 class="page-title">{esc(page_title)}</h1>
                <div class="top-actions">
                    <a href="{esc(notif_open_url)}" class="notifications-btn" title="Notificações">
                        <i class="fas fa-bell"></i>
                        {badge_top}
                    </a>
                </div>
            </div>

            <div class="content-area">
                {_render_flash(flash)}
                {content_html}
            </div>
        </main>
    </div>
    {notif_modal}
    {extra_modal_html}"""

    return _page_shell(title, "", body)


def render_login_page(error: str | None = None, email_value: str = "") -> str:
    error_html = ""
    if error:
        error_html = f"""
        <div class="error-message">
            <i class="fas fa-exclamation-circle"></i>
            <span>{esc(error)}</span>
        </div>"""

    body = f"""
    <div class="login-container">
        <div class="login-box">
            <div class="logo-section">
                <i class="fas fa-clock logo-icon"></i>
                <h1 class="app-title">Turno</h1>
                <p class="app-subtitle">Gestão Simples de Turnos</p>
            </div>

            <form method="post" action="/login" class="login-form">
                <div class="form-group">
                    <label for="email">
                        <i class="fas fa-envelope"></i> Email
                    </label>
                    <input type="email" id="email" name="email" value="{esc(email_value)}" placeholder="seu@email.com" required>
                </div>

                <div class="form-group">
                    <label for="senha">
                        <i class="fas fa-lock"></i> Senha
                    </label>
                    <input type="password" id="senha" name="senha" placeholder="••••••••" required>
                </div>

                {error_html}

                <button type="submit" class="btn-primary btn-block">
                    <i class="fas fa-sign-in-alt"></i> Entrar
                </button>
            </form>

            <div class="demo-credentials">
                <p class="demo-title"><strong>Credenciais de Demo:</strong></p>
                <div class="demo-users">
                    <div class="demo-user">
                        <strong>Gerente:</strong><br>
                        gerente@turno.com / gerente123
                    </div>
                    <div class="demo-user">
                        <strong>Funcionário:</strong><br>
                        joao@turno.com / func123
                    </div>
                </div>
            </div>
        </div>
    </div>"""

    return _page_shell("Turno - Gestão Simples de Turnos", "login-page", body)


# ---------------------------------------------------------------------------
# Dashboard do Gerente
# ---------------------------------------------------------------------------
def _render_day_modal(
    day_str: str,
    day_turnos: list[dict[str, Any]],
    usuarios_map: dict[str, dict[str, Any]],
    close_url: str,
    week_str: str,
) -> str:
    if not day_turnos:
        inner = f"""
        <div class="empty-state">
            <i class="fas fa-calendar-times"></i>
            <p>Nenhum turno neste dia.</p>
            <div style="margin-top: 16px;">
                <a href="/gerente?page=criar-turno&amp;data={esc(day_str)}" class="btn-primary btn-small">
                    <i class="fas fa-plus"></i> Criar Turno
                </a>
            </div>
        </div>"""
    else:
        cards = []
        for t in day_turnos:
            u = usuarios_map.get(t["funcionario_id"])
            nome = u["nome"] if u else "Desconhecido"
            obs_html = f'<p class="shift-detail-obs"><i class="fas fa-comment"></i> {esc(t["observacoes"])}</p>' if t.get("observacoes") else ""
            cards.append(
                f"""
                <div class="shift-detail-card">
                    <div class="shift-detail-header">
                        <div>
                            <strong>{esc(nome)}</strong>
                            <span class="calendar-shift {esc(t['tipo'])}" style="display:inline-block; margin-left: 8px;">{esc(t['tipo'])}</span>
                            <span class="status-badge status-{esc(t['status'])}" style="margin-left: 4px;">{esc(t['status'])}</span>
                        </div>
                        <span class="shift-detail-time">{esc(t['hora_inicio'])} - {esc(t['hora_fim'])}</span>
                    </div>
                    {obs_html}
                    <div class="shift-detail-actions">
                        <form method="post" action="/gerente/turnos/{esc(t['id'])}/falta" class="inline-form">
                            <input type="hidden" name="week" value="{esc(week_str)}">
                            <input type="hidden" name="day" value="{esc(day_str)}">
                            <button type="submit" class="btn-warning btn-small">
                                <i class="fas fa-exclamation-triangle"></i> Marcar Falta
                            </button>
                        </form>
                        <form method="post" action="/gerente/turnos/{esc(t['id'])}/atraso" class="inline-form">
                            <input type="hidden" name="week" value="{esc(week_str)}">
                            <input type="hidden" name="day" value="{esc(day_str)}">
                            <input type="number" name="minutos_atraso" min="1" max="480" value="15" class="input-compact" aria-label="Minutos de atraso" required>
                            <button type="submit" class="btn-secondary btn-small">
                                <i class="fas fa-clock"></i> Atraso (min)
                            </button>
                        </form>
                        <form method="post" action="/gerente/turnos/{esc(t['id'])}/horas" class="inline-form">
                            <input type="hidden" name="week" value="{esc(week_str)}">
                            <input type="hidden" name="day" value="{esc(day_str)}">
                            <input type="time" name="hora_entrada" value="{esc(t['hora_inicio'])}" class="input-compact" required>
                            <input type="time" name="hora_saida" value="{esc(t['hora_fim'])}" class="input-compact" required>
                            <button type="submit" class="btn-success btn-small">
                                <i class="fas fa-check"></i> Registar Horas
                            </button>
                        </form>
                        <form method="post" action="/gerente/turnos/{esc(t['id'])}/excluir" class="inline-form">
                            <input type="hidden" name="week" value="{esc(week_str)}">
                            <input type="hidden" name="day" value="{esc(day_str)}">
                            <button type="submit" class="btn-danger btn-small" title="Excluir turno">
                                <i class="fas fa-trash"></i>
                            </button>
                        </form>
                    </div>
                </div>"""
            )
        inner = "\n".join(cards)

    return f"""
    <div id="dayModal" class="modal active">
        <a href="{esc(close_url)}" class="modal-backdrop" aria-label="Fechar"></a>
        <div class="modal-content modal-content-elevated modal-wide">
            <div class="modal-header">
                <h3 class="modal-title">Turnos em {esc(format_date(day_str))}</h3>
                <a href="{esc(close_url)}" class="modal-close" aria-label="Fechar">
                    <i class="fas fa-times"></i>
                </a>
            </div>
            <div class="modal-body" style="max-height: 70vh; overflow-y: auto;">
                {inner}
            </div>
        </div>
    </div>"""


def render_dashboard_gerente(
    *,
    user: dict[str, Any],
    page: str,
    resumo: dict[str, Any],
    trocas_pendentes_count: int,
    usuarios_map: dict[str, dict[str, Any]],
    funcionarios_ativos: list[dict[str, Any]],
    funcionarios_todos: list[dict[str, Any]],
    week_start: date,
    turnos_semana: list[dict[str, Any]],
    selected_day: str | None,
    default_turno_date: str,
    trocas: list[dict[str, Any]],
    turnos_map: dict[str, dict[str, Any]],
    relatorio: dict[str, Any],
    notificacoes: list[dict[str, Any]],
    notif_unread: int,
    notif_modal_open: bool,
    current_query: dict[str, str],
    flash: tuple[str, str] | None = None,
) -> str:
    titles = {
        "resumo": "Resumo",
        "turnos": "Turnos",
        "criar-turno": "Criar Turno",
        "trocas": "Pedidos de Troca",
        "funcionarios": "Funcionários",
        "relatorios": "Relatórios",
    }
    page_title = titles.get(page, "Resumo")

    nav_items = [
        {"label": "Resumo", "icon": "fa-home", "href": "/gerente?page=resumo", "active": page == "resumo"},
        {"label": "Turnos", "icon": "fa-calendar-alt", "href": "/gerente?page=turnos", "active": page == "turnos"},
        {"label": "Criar Turno", "icon": "fa-plus-circle", "href": "/gerente?page=criar-turno", "active": page == "criar-turno"},
        {
            "label": "Pedidos de Troca",
            "icon": "fa-exchange-alt",
            "href": "/gerente?page=trocas",
            "active": page == "trocas",
            "badge": trocas_pendentes_count if trocas_pendentes_count > 0 else 0,
        },
        {"label": "Funcionários", "icon": "fa-users", "href": "/gerente?page=funcionarios", "active": page == "funcionarios"},
        {"label": "Relatórios", "icon": "fa-chart-bar", "href": "/gerente?page=relatorios", "active": page == "relatorios"},
    ]

    extra_modal = ""

    if page == "turnos":
        week_dates = get_week_dates(week_start)
        today = date.today()
        prev_week = (week_dates[0] - timedelta(days=7)).isoformat()
        next_week = (week_dates[0] + timedelta(days=7)).isoformat()
        week_str = week_dates[0].isoformat()

        headers_html = "".join(f'<div class="calendar-day-header">{esc(d)}</div>' for d in DAY_NAMES_PT)
        days_html = []
        for d in week_dates:
            d_str = d.isoformat()
            today_cls = "today" if d == today else ""
            day_turnos = [t for t in turnos_semana if t["data"] == d_str]
            pills = []
            for t in day_turnos:
                u = usuarios_map.get(t["funcionario_id"])
                primeiro_nome = u["nome"].split(" ")[0] if u else "Desconhecido"
                full_nome = u["nome"] if u else "Desconhecido"
                pills.append(
                    f'<div class="calendar-shift {esc(t["tipo"])}" title="{esc(full_nome)} - {esc(t["hora_inicio"])} às {esc(t["hora_fim"])}">'
                    f'{esc(primeiro_nome)} {esc(t["hora_inicio"])}</div>'
                )
            days_html.append(
                f"""
                <a href="/gerente?page=turnos&amp;week={esc(week_str)}&amp;day={esc(d_str)}" class="calendar-day {today_cls}">
                    <div class="calendar-day-number">{d.day}</div>
                    {"".join(pills)}
                </a>"""
            )

        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-calendar"></i> Calendário de Turnos</h2>
            </div>
            <div class="card-body">
                <div class="calendar-header">
                    <div class="calendar-nav">
                        <a href="/gerente?page=turnos&amp;week={esc(prev_week)}" class="btn-secondary btn-small">
                            <i class="fas fa-chevron-left"></i>
                        </a>
                        <div class="calendar-month">{esc(format_month_year(week_dates[0]))}</div>
                        <a href="/gerente?page=turnos&amp;week={esc(next_week)}" class="btn-secondary btn-small">
                            <i class="fas fa-chevron-right"></i>
                        </a>
                    </div>
                    <a href="/gerente?page=criar-turno" class="btn-primary btn-small">
                        <i class="fas fa-plus"></i> Criar Turno
                    </a>
                </div>
                <div class="calendar-grid">
                    {headers_html}
                    {"".join(days_html)}
                </div>
                <p class="calendar-hint"><i class="fas fa-info-circle"></i> Clique num dia para ver detalhes, registar horas, marcar faltas/atrasos ou excluir turnos.</p>
            </div>
        </div>"""

        if selected_day:
            day_turnos = [t for t in turnos_semana if t["data"] == selected_day]
            extra_modal = _render_day_modal(
                day_str=selected_day,
                day_turnos=day_turnos,
                usuarios_map=usuarios_map,
                close_url=f"/gerente?page=turnos&week={week_str}",
                week_str=week_str,
            )

    elif page == "criar-turno":
        today_str = date.today().isoformat()
        options_html = '<option value="">Selecione um funcionário</option>' + "".join(
            f'<option value="{esc(f["id"])}">{esc(f["nome"])}</option>' for f in funcionarios_ativos
        )
        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-plus-circle"></i> Criar Novo Turno</h2>
            </div>
            <div class="card-body">
                <form method="post" action="/gerente/turnos">
                    <div class="form-grid">
                        <div class="form-group">
                            <label for="turnoFuncionario"><i class="fas fa-user"></i> Funcionário</label>
                            <select id="turnoFuncionario" name="funcionario_id" required>{options_html}</select>
                        </div>
                        <div class="form-group">
                            <label for="turnoData"><i class="fas fa-calendar"></i> Data</label>
                            <input type="date" id="turnoData" name="data" value="{esc(default_turno_date)}" min="{esc(today_str)}" required>
                        </div>
                        <div class="form-group">
                            <label for="turnoHoraInicio"><i class="fas fa-clock"></i> Hora Início</label>
                            <input type="time" id="turnoHoraInicio" name="hora_inicio" value="09:00" required>
                        </div>
                        <div class="form-group">
                            <label for="turnoHoraFim"><i class="fas fa-clock"></i> Hora Fim</label>
                            <input type="time" id="turnoHoraFim" name="hora_fim" value="17:00" required>
                        </div>
                        <div class="form-group">
                            <label for="turnoTipo"><i class="fas fa-sun"></i> Tipo</label>
                            <select id="turnoTipo" name="tipo" required>
                                <option value="manha">Manhã</option>
                                <option value="tarde">Tarde</option>
                                <option value="noite">Noite</option>
                            </select>
                        </div>
                        <div class="form-group form-group-full">
                            <label for="turnoObservacoes"><i class="fas fa-comment"></i> Observações (opcional)</label>
                            <textarea id="turnoObservacoes" name="observacoes" placeholder="Adicione observações sobre este turno..."></textarea>
                        </div>
                    </div>
                    <div style="display: flex; gap: 12px; justify-content: flex-end;">
                        <button type="reset" class="btn-secondary"><i class="fas fa-times"></i> Limpar</button>
                        <button type="submit" class="btn-primary"><i class="fas fa-check"></i> Criar Turno</button>
                    </div>
                </form>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-calendar-week"></i> Criação Rápida Semanal</h2>
            </div>
            <div class="card-body">
                <p style="margin-bottom: 16px; color: var(--gray-600);">
                    Crie turnos para toda a semana (segunda a sexta, 09:00 às 17:00) distribuídos entre os funcionários ativos.
                </p>
                <form method="post" action="/gerente/turnos/semana">
                    <div class="form-grid">
                        <div class="form-group form-group-full">
                            <label for="semanaInicio"><i class="fas fa-calendar-week"></i> Semana Inicial</label>
                            <input type="date" id="semanaInicio" name="semana_inicio" value="{esc(today_str)}" min="{esc(today_str)}" required>
                        </div>
                    </div>
                    <button type="submit" class="btn-success">
                        <i class="fas fa-magic"></i> Criar Turnos da Semana
                    </button>
                </form>
            </div>
        </div>"""

    elif page == "trocas":
        if not trocas:
            rows_html = '<tr><td colspan="7" class="text-center">Nenhum pedido de troca</td></tr>'
        else:
            rows = []
            for tr in trocas:
                turno = turnos_map.get(tr["turno_id"])
                solic = usuarios_map.get(tr["solicitante_id"])
                subst = usuarios_map.get(tr["substituto_id"])
                turno_label = f"{format_date(turno['data'])} {turno['hora_inicio']}" if turno else "N/A"
                if tr["status"] == "pendente":
                    actions_html = f"""
                    <div style="display: flex; gap: 6px;">
                        <form method="post" action="/gerente/trocas/{esc(tr['id'])}/aprovar" class="inline-form">
                            <button type="submit" class="btn-success btn-small" title="Aprovar">
                                <i class="fas fa-check"></i>
                            </button>
                        </form>
                        <form method="post" action="/gerente/trocas/{esc(tr['id'])}/rejeitar" class="inline-form">
                            <button type="submit" class="btn-danger btn-small" title="Rejeitar">
                                <i class="fas fa-times"></i>
                            </button>
                        </form>
                    </div>"""
                else:
                    actions_html = "-"

                rows.append(
                    f"""
                    <tr>
                        <td>{esc(solic['nome'] if solic else 'Desconhecido')}</td>
                        <td>{esc(subst['nome'] if subst else 'Desconhecido')}</td>
                        <td>{esc(turno_label)}</td>
                        <td>{esc(tr.get('motivo') or '-')}</td>
                        <td>{esc(format_datetime(tr.get('data_solicitacao')))}</td>
                        <td><span class="status-badge status-{esc(tr['status'])}">{esc(tr['status'])}</span></td>
                        <td>{actions_html}</td>
                    </tr>"""
                )
            rows_html = "\n".join(rows)

        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-exchange-alt"></i> Pedidos de Troca de Turno</h2>
            </div>
            <div class="card-body">
                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Solicitante</th>
                                <th>Substituto</th>
                                <th>Turno</th>
                                <th>Motivo</th>
                                <th>Data</th>
                                <th>Status</th>
                                <th>Ações</th>
                            </tr>
                        </thead>
                        <tbody>{rows_html}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    elif page == "funcionarios":
        if not funcionarios_todos:
            rows_html = '<tr><td colspan="4" class="text-center">Nenhum funcionário cadastrado</td></tr>'
        else:
            rows_html = "\n".join(
                f"""
                <tr>
                    <td>{esc(f['nome'])}</td>
                    <td>{esc(f['email'])}</td>
                    <td>{esc(f['telefone'])}</td>
                    <td><span class="status-badge status-{'concluido' if f['ativo'] else 'falta'}">{'Ativo' if f['ativo'] else 'Inativo'}</span></td>
                </tr>"""
                for f in funcionarios_todos
            )
        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-users"></i> Funcionários</h2>
            </div>
            <div class="card-body">
                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Nome</th>
                                <th>Email</th>
                                <th>Telefone</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>{rows_html}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    elif page == "relatorios":
        periodo_sel = relatorio["periodo"]
        func_sel = relatorio["funcionario_id"]
        func_opts = '<option value="">Todos</option>' + "".join(
            f'<option value="{esc(f["id"])}" {"selected" if f["id"] == func_sel else ""}>{esc(f["nome"])}</option>'
            for f in funcionarios_ativos
        )
        atrasos_info = relatorio["relatorio_atrasos"]
        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-chart-bar"></i> Relatórios</h2>
            </div>
            <div class="card-body">
                <form method="get" action="/gerente">
                    <input type="hidden" name="page" value="relatorios">
                    <div class="form-grid">
                        <div class="form-group">
                            <label for="relatorioPeriodo">Período</label>
                            <select id="relatorioPeriodo" name="periodo">
                                <option value="semana" {"selected" if periodo_sel == "semana" else ""}>Esta Semana</option>
                                <option value="mes" {"selected" if periodo_sel == "mes" else ""}>Este Mês</option>
                                <option value="trimestre" {"selected" if periodo_sel == "trimestre" else ""}>Últimos 3 Meses</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label for="relatorioFuncionario">Funcionário</label>
                            <select id="relatorioFuncionario" name="funcionario_id">{func_opts}</select>
                        </div>
                    </div>
                    <button type="submit" class="btn-primary btn-small">
                        <i class="fas fa-filter"></i> Filtrar Relatório
                    </button>
                </form>

                <p class="report-range">
                    Período analisado: <strong>{esc(format_date(relatorio['data_inicio']))}</strong> até <strong>{esc(format_date(relatorio['data_fim']))}</strong>
                </p>

                <div class="stats-grid mt-3">
                    <div class="stat-card">
                        <div class="stat-label">Total de Horas</div>
                        <div class="stat-value">{esc(format_hours_value(relatorio['total_horas']))}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">Turnos Concluídos</div>
                        <div class="stat-value">{esc(relatorio['turnos_concluidos'])}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">Faltas</div>
                        <div class="stat-value">{esc(relatorio['faltas'])}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">Atrasos</div>
                        <div class="stat-value">{esc(relatorio['atrasos'])}</div>
                    </div>
                </div>

                <div class="report-summary-box">
                    <h3><i class="fas fa-clock"></i> Detalhe de Atrasos Registados</h3>
                    <p>
                        Total de registos com atraso: <strong>{esc(atrasos_info['total'])}</strong> |
                        Minutos acumulados: <strong>{esc(atrasos_info['totalMinutos'])} min</strong> |
                        Média por atraso: <strong>{esc(atrasos_info['mediaMinutos'])} min</strong>
                    </p>
                </div>
            </div>
        </div>"""

    else:  # resumo
        prox = resumo["proximos_turnos"]
        if not prox:
            rows_html = '<tr><td colspan="5" class="text-center">Nenhum turno agendado</td></tr>'
        else:
            rows_html = "\n".join(
                f"""
                <tr>
                    <td>{esc(format_date(t['data']))}</td>
                    <td>{esc(usuarios_map.get(t['funcionario_id'], {}).get('nome', 'Desconhecido'))}</td>
                    <td>{esc(t['hora_inicio'])} - {esc(t['hora_fim'])}</td>
                    <td><span class="calendar-shift {esc(t['tipo'])}">{esc(t['tipo'])}</span></td>
                    <td><span class="status-badge status-{esc(t['status'])}">{esc(t['status'])}</span></td>
                </tr>"""
                for t in prox
            )

        content_html = f"""
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Turnos Esta Semana</span>
                    <div class="stat-icon blue"><i class="fas fa-calendar-check"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_turnos_semanais'])}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Pedidos Pendentes</span>
                    <div class="stat-icon yellow"><i class="fas fa-hourglass-half"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_pedidos_pendentes'])}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Funcionários Ativos</span>
                    <div class="stat-icon green"><i class="fas fa-user-check"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_funcionarios'])}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Faltas Este Mês</span>
                    <div class="stat-icon red"><i class="fas fa-exclamation-triangle"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_faltas'])}</div>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-calendar-week"></i> Turnos Próximos</h2>
            </div>
            <div class="card-body">
                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Data</th>
                                <th>Funcionário</th>
                                <th>Horário</th>
                                <th>Tipo</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>{rows_html}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    base_q = {k: v for k, v in current_query.items() if k != "notif"}
    open_q = dict(base_q, notif="1")
    notif_open_url = "/gerente?" + urlencode(open_q)
    notif_close_url = "/gerente?" + urlencode(base_q)

    return _render_dashboard_layout(
        title="Dashboard Gerente - Turno",
        user=user,
        role_label="Gerente",
        role_badge_cls="badge-manager",
        nav_items=nav_items,
        page_title=page_title,
        content_html=content_html,
        notif_unread=notif_unread,
        notif_open_url=notif_open_url,
        notif_close_url=notif_close_url,
        notif_modal_open=notif_modal_open,
        notificacoes=notificacoes,
        flash=flash,
        extra_modal_html=extra_modal,
    )


# ---------------------------------------------------------------------------
# Dashboard do Funcionário
# ---------------------------------------------------------------------------
def render_dashboard_funcionario(
    *,
    user: dict[str, Any],
    page: str,
    resumo: dict[str, Any],
    week_start: date,
    turnos_semana: list[dict[str, Any]],
    turnos_disponiveis: list[dict[str, Any]],
    colegas: list[dict[str, Any]],
    minhas_trocas: list[dict[str, Any]],
    turnos_map: dict[str, dict[str, Any]],
    usuarios_map: dict[str, dict[str, Any]],
    historico_periodo: str,
    historico_turnos: list[dict[str, Any]],
    historico_horas_map: dict[str, dict[str, Any]],
    notificacoes: list[dict[str, Any]],
    notif_unread: int,
    notif_modal_open: bool,
    current_query: dict[str, str],
    flash: tuple[str, str] | None = None,
) -> str:
    titles = {
        "meus-turnos": "Meus Turnos",
        "solicitar-troca": "Solicitar Troca",
        "historico": "Histórico",
    }
    page_title = titles.get(page, "Meus Turnos")

    nav_items = [
        {"label": "Meus Turnos", "icon": "fa-calendar-alt", "href": "/funcionario?page=meus-turnos", "active": page == "meus-turnos"},
        {"label": "Solicitar Troca", "icon": "fa-exchange-alt", "href": "/funcionario?page=solicitar-troca", "active": page == "solicitar-troca"},
        {"label": "Histórico", "icon": "fa-history", "href": "/funcionario?page=historico", "active": page == "historico"},
    ]

    if page == "solicitar-troca":
        if not turnos_disponiveis:
            turno_opts = '<option value="">Nenhum turno disponível para troca</option>'
        else:
            turno_opts = '<option value="">Selecione um turno</option>' + "".join(
                f'<option value="{esc(t["id"])}">{esc(format_date(t["data"]))} - {esc(t["hora_inicio"])} às {esc(t["hora_fim"])} ({esc(t["tipo"])})</option>'
                for t in turnos_disponiveis
            )

        colega_opts = '<option value="">Selecione um colega</option>' + "".join(
            f'<option value="{esc(c["id"])}">{esc(c["nome"])}</option>' for c in colegas
        )

        if not minhas_trocas:
            trocas_rows = '<tr><td colspan="5" class="text-center">Nenhuma solicitação de troca</td></tr>'
        else:
            rows = []
            for tr in minhas_trocas:
                turno = turnos_map.get(tr["turno_id"])
                subst = usuarios_map.get(tr["substituto_id"])
                turno_label = f"{format_date(turno['data'])} {turno['hora_inicio']}" if turno else "N/A"
                rows.append(
                    f"""
                    <tr>
                        <td>{esc(turno_label)}</td>
                        <td>{esc(subst['nome'] if subst else 'Desconhecido')}</td>
                        <td>{esc(tr.get('motivo', ''))}</td>
                        <td>{esc(format_datetime(tr.get('data_solicitacao')))}</td>
                        <td><span class="status-badge status-{esc(tr['status'])}">{esc(tr['status'])}</span></td>
                    </tr>"""
                )
            trocas_rows = "\n".join(rows)

        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-exchange-alt"></i> Solicitar Troca de Turno</h2>
            </div>
            <div class="card-body">
                <p style="margin-bottom: 24px; color: var(--gray-600);">
                    Selecione o turno que deseja trocar e escolha um colega para substituí-lo. O gerente precisará aprovar a solicitação.
                </p>
                <form method="post" action="/funcionario/trocas">
                    <div class="form-grid">
                        <div class="form-group form-group-full">
                            <label for="trocaTurno"><i class="fas fa-calendar"></i> Selecionar Meu Turno</label>
                            <select id="trocaTurno" name="turno_id" required>{turno_opts}</select>
                        </div>
                        <div class="form-group form-group-full">
                            <label for="trocaSubstituto"><i class="fas fa-user"></i> Selecionar Substituto</label>
                            <select id="trocaSubstituto" name="substituto_id" required>{colega_opts}</select>
                        </div>
                        <div class="form-group form-group-full">
                            <label for="trocaMotivo"><i class="fas fa-comment"></i> Motivo da Troca</label>
                            <textarea id="trocaMotivo" name="motivo" placeholder="Explique o motivo da solicitação..." required></textarea>
                        </div>
                    </div>
                    <div style="display: flex; gap: 12px; justify-content: flex-end;">
                        <button type="reset" class="btn-secondary"><i class="fas fa-times"></i> Cancelar</button>
                        <button type="submit" class="btn-primary"><i class="fas fa-paper-plane"></i> Enviar Solicitação</button>
                    </div>
                </form>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-list-alt"></i> Minhas Solicitações</h2>
            </div>
            <div class="card-body">
                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Turno</th>
                                <th>Substituto</th>
                                <th>Motivo</th>
                                <th>Data Solicitação</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>{trocas_rows}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    elif page == "historico":
        if not historico_turnos:
            rows_html = '<tr><td colspan="5" class="text-center">Nenhum turno no período selecionado</td></tr>'
        else:
            rows = []
            for t in historico_turnos:
                hora_reg = historico_horas_map.get(t["id"])
                horas_txt = (
                    format_hours_value(hora_reg["total_horas"])
                    if hora_reg
                    else calcular_horas(t["hora_inicio"], t["hora_fim"])
                )
                rows.append(
                    f"""
                    <tr>
                        <td>{esc(format_date(t['data']))}</td>
                        <td>{esc(t['hora_inicio'])} - {esc(t['hora_fim'])}</td>
                        <td><span class="calendar-shift {esc(t['tipo'])}">{esc(t['tipo'])}</span></td>
                        <td>{esc(horas_txt)}</td>
                        <td><span class="status-badge status-{esc(t['status'])}">{esc(t['status'])}</span></td>
                    </tr>"""
                )
            rows_html = "\n".join(rows)

        content_html = f"""
        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-history"></i> Histórico de Turnos</h2>
            </div>
            <div class="card-body">
                <form method="get" action="/funcionario" class="mb-3">
                    <input type="hidden" name="page" value="historico">
                    <div class="form-grid">
                        <div class="form-group">
                            <label for="historicoPeriodo">Período</label>
                            <select id="historicoPeriodo" name="periodo">
                                <option value="mes" {"selected" if historico_periodo == "mes" else ""}>Este Mês</option>
                                <option value="trimestre" {"selected" if historico_periodo == "trimestre" else ""}>Últimos 3 Meses</option>
                                <option value="ano" {"selected" if historico_periodo == "ano" else ""}>Este Ano</option>
                            </select>
                        </div>
                    </div>
                    <button type="submit" class="btn-primary btn-small">
                        <i class="fas fa-filter"></i> Aplicar Período
                    </button>
                </form>

                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Data</th>
                                <th>Horário</th>
                                <th>Tipo</th>
                                <th>Horas Trabalhadas</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>{rows_html}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    else:  # meus-turnos
        proximo = resumo["proximo_turno"]
        proximo_txt = (
            f"{format_date(proximo['data'])} {proximo['hora_inicio']}" if proximo else "Nenhum agendado"
        )
        week_dates = get_week_dates(week_start)
        today = date.today()
        prev_week = (week_dates[0] - timedelta(days=7)).isoformat()
        next_week = (week_dates[0] + timedelta(days=7)).isoformat()

        headers_html = "".join(f'<div class="calendar-day-header">{esc(d)}</div>' for d in DAY_NAMES_PT)
        days_html = []
        for d in week_dates:
            d_str = d.isoformat()
            today_cls = "today" if d == today else ""
            day_turnos = [t for t in turnos_semana if t["data"] == d_str]
            pills = "".join(
                f'<div class="calendar-shift {esc(t["tipo"])}">{esc(t["hora_inicio"])} - {esc(t["hora_fim"])}</div>'
                for t in day_turnos
            )
            days_html.append(
                f"""
                <div class="calendar-day {today_cls}">
                    <div class="calendar-day-number">{d.day}</div>
                    {pills}
                </div>"""
            )

        prox_list = resumo["proximos_turnos"]
        if not prox_list:
            prox_rows = '<tr><td colspan="5" class="text-center">Nenhum turno agendado</td></tr>'
        else:
            prox_rows = "\n".join(
                f"""
                <tr>
                    <td>{esc(format_date(t['data']))}</td>
                    <td>{esc(t['hora_inicio'])} - {esc(t['hora_fim'])}</td>
                    <td><span class="calendar-shift {esc(t['tipo'])}">{esc(t['tipo'])}</span></td>
                    <td><span class="status-badge status-{esc(t['status'])}">{esc(t['status'])}</span></td>
                    <td>{esc(t.get('observacoes') or '-')}</td>
                </tr>"""
                for t in prox_list
            )

        content_html = f"""
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Próximo Turno</span>
                    <div class="stat-icon blue"><i class="fas fa-calendar-day"></i></div>
                </div>
                <div class="stat-value" style="font-size: 20px;">{esc(proximo_txt)}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Turnos Esta Semana</span>
                    <div class="stat-icon green"><i class="fas fa-calendar-check"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_turnos_semanais'])}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Horas Este Mês</span>
                    <div class="stat-icon yellow"><i class="fas fa-clock"></i></div>
                </div>
                <div class="stat-value">{esc(format_hours_value(resumo['stat_horas_mes']))}</div>
            </div>
            <div class="stat-card">
                <div class="stat-header">
                    <span class="stat-label">Trocas Pendentes</span>
                    <div class="stat-icon red"><i class="fas fa-hourglass-half"></i></div>
                </div>
                <div class="stat-value">{esc(resumo['stat_trocas_pendentes'])}</div>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-calendar-week"></i> Meu Calendário Semanal</h2>
            </div>
            <div class="card-body">
                <div class="calendar-header">
                    <div class="calendar-nav">
                        <a href="/funcionario?page=meus-turnos&amp;week={esc(prev_week)}" class="btn-secondary btn-small">
                            <i class="fas fa-chevron-left"></i>
                        </a>
                        <div class="calendar-month">{esc(format_month_year(week_dates[0]))}</div>
                        <a href="/funcionario?page=meus-turnos&amp;week={esc(next_week)}" class="btn-secondary btn-small">
                            <i class="fas fa-chevron-right"></i>
                        </a>
                    </div>
                </div>
                <div class="calendar-grid">
                    {headers_html}
                    {"".join(days_html)}
                </div>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <h2 class="card-title"><i class="fas fa-list"></i> Próximos Turnos</h2>
            </div>
            <div class="card-body">
                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>Data</th>
                                <th>Horário</th>
                                <th>Tipo</th>
                                <th>Status</th>
                                <th>Observações</th>
                            </tr>
                        </thead>
                        <tbody>{prox_rows}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    base_q = {k: v for k, v in current_query.items() if k != "notif"}
    open_q = dict(base_q, notif="1")
    notif_open_url = "/funcionario?" + urlencode(open_q)
    notif_close_url = "/funcionario?" + urlencode(base_q)

    return _render_dashboard_layout(
        title="Dashboard Funcionário - Turno",
        user=user,
        role_label="Funcionário",
        role_badge_cls="badge-employee",
        nav_items=nav_items,
        page_title=page_title,
        content_html=content_html,
        notif_unread=notif_unread,
        notif_open_url=notif_open_url,
        notif_close_url=notif_close_url,
        notif_modal_open=notif_modal_open,
        notificacoes=notificacoes,
        flash=flash,
    )
