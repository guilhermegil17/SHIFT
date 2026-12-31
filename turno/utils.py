"""Funções utilitárias de data, hora e formatação (pt-BR/pt-PT)."""

from __future__ import annotations

import calendar
import time
from datetime import date, datetime, timedelta

MONTH_NAMES_PT = [
    "",
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
]

DAY_NAMES_PT = [
    "Segunda",
    "Terça",
    "Quarta",
    "Quinta",
    "Sexta",
    "Sábado",
    "Domingo",
]


def now_ms() -> int:
    """Retorna o timestamp atual em milissegundos (compatível com o esquema original)."""
    return int(time.time() * 1000)


def format_date(date_string: str) -> str:
    """Converte YYYY-MM-DD para DD/MM/YYYY."""
    if not date_string or "-" not in date_string:
        return date_string or ""
    parts = date_string.split("-")
    if len(parts) != 3:
        return date_string
    year, month, day = parts
    return f"{day}/{month}/{year}"


def format_datetime(timestamp_ms: int | float | None) -> str:
    """Converte timestamp em milissegundos para DD/MM/YYYY HH:MM:SS."""
    if timestamp_ms is None:
        return "-"
    dt = datetime.fromtimestamp(float(timestamp_ms) / 1000.0)
    return dt.strftime("%d/%m/%Y %H:%M:%S")


def format_time(time_string: str) -> str:
    """Normaliza hora para HH:MM."""
    return (time_string or "")[:5]


def parse_date(date_string: str | None, fallback: date | None = None) -> date:
    """Faz parse de YYYY-MM-DD com fallback seguro."""
    if date_string:
        try:
            return date.fromisoformat(date_string[:10])
        except ValueError:
            pass
    return fallback if fallback is not None else date.today()


def get_monday(ref_date: date | None = None) -> date:
    """Retorna a segunda-feira da semana de ref_date (corrige caso de domingo do JS)."""
    d = ref_date if ref_date is not None else date.today()
    return d - timedelta(days=d.weekday())


def get_week_dates(start_date: date | None = None) -> list[date]:
    """Retorna as 7 datas da semana (segunda a domingo)."""
    monday = get_monday(start_date)
    return [monday + timedelta(days=i) for i in range(7)]


def month_bounds(ref_date: date | None = None) -> tuple[date, date]:
    """Retorna o primeiro e último dia do mês de ref_date."""
    d = ref_date if ref_date is not None else date.today()
    last_day = calendar.monthrange(d.year, d.month)[1]
    return date(d.year, d.month, 1), date(d.year, d.month, last_day)


def subtract_months(ref_date: date, months: int) -> date:
    """Subtrai N meses mantendo um dia válido no mês de destino."""
    month_index = ref_date.year * 12 + (ref_date.month - 1) - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = min(ref_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def format_month_year(ref_date: date) -> str:
    """Exibe 'Dezembro de 2026'."""
    return f"{MONTH_NAMES_PT[ref_date.month]} de {ref_date.year}"


def _minutes_diff(hora_inicio: str, hora_fim: str) -> int:
    hi, mi = map(int, format_time(hora_inicio).split(":"))
    hf, mf = map(int, format_time(hora_fim).split(":"))
    inicio = hi * 60 + mi
    fim = hf * 60 + mf
    diff = fim - inicio
    if diff < 0:
        # Suporta turnos que atravessam a meia-noite (ex.: 22:00 - 04:00)
        diff += 24 * 60
    return diff


def calcular_horas(hora_inicio: str, hora_fim: str) -> str:
    """Calcula duração formatada como '8h' ou '7h30min'."""
    diff = _minutes_diff(hora_inicio, hora_fim)
    horas, minutos = divmod(diff, 60)
    if minutos > 0:
        return f"{horas}h{minutos}min"
    return f"{horas}h"


def calcular_horas_decimal(hora_inicio: str, hora_fim: str) -> float:
    """Calcula duração decimal arredondada a 2 casas (ex.: 7.5)."""
    diff = _minutes_diff(hora_inicio, hora_fim)
    return round(diff / 60.0, 2)


def add_minutes_to_time(hora_str: str, minutes: int) -> str:
    """Soma minutos a uma hora HH:MM (com wrap de 24h)."""
    dt = datetime.strptime(format_time(hora_str), "%H:%M") + timedelta(minutes=minutes)
    return dt.strftime("%H:%M")


def calcular_atraso_minutos(hora_planejada: str, hora_real: str) -> int:
    """Calcula minutos de atraso (>= 0) entre hora planeada e real."""
    hp, mp = map(int, format_time(hora_planejada).split(":"))
    hr, mr = map(int, format_time(hora_real).split(":"))
    return max(0, (hr * 60 + mr) - (hp * 60 + mp))


def time_ago(timestamp_ms: int | float | None) -> str:
    """Retorna texto relativo em português ('agora mesmo', '5 min atrás', etc.)."""
    if timestamp_ms is None:
        return ""
    seconds = int((now_ms() - int(timestamp_ms)) / 1000)
    if seconds < 60:
        return "agora mesmo"
    if seconds < 3600:
        return f"{seconds // 60} min atrás"
    if seconds < 86400:
        return f"{seconds // 3600} h atrás"
    if seconds < 604800:
        return f"{seconds // 86400} dias atrás"
    dt = datetime.fromtimestamp(float(timestamp_ms) / 1000.0)
    return dt.strftime("%d/%m/%Y")


def format_hours_value(value: float | int) -> str:
    """Formata horas decimais removendo .0 desnecessário."""
    rounded = round(float(value), 2)
    if rounded.is_integer():
        return f"{int(rounded)}h"
    return f"{rounded:g}h"
