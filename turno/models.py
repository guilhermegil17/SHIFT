"""Modelos Pydantic para validação da API REST."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TipoUsuario = Literal["gerente", "funcionario"]
TipoTurno = Literal["manha", "tarde", "noite"]
StatusTurno = Literal["agendado", "concluido", "falta", "atraso"]
StatusTroca = Literal["pendente", "aprovada", "rejeitada"]


class LoginRequest(BaseModel):
    email: str
    senha: str


class TurnoCreate(BaseModel):
    funcionario_id: str
    data: str
    hora_inicio: str
    hora_fim: str
    tipo: TipoTurno
    observacoes: str = ""


class TurnoUpdate(BaseModel):
    funcionario_id: str | None = None
    data: str | None = None
    hora_inicio: str | None = None
    hora_fim: str | None = None
    tipo: TipoTurno | None = None
    status: StatusTurno | None = None
    observacoes: str | None = None


class TurnoSemanaCreate(BaseModel):
    semana_inicio: str


class TrocaCreate(BaseModel):
    turno_id: str
    solicitante_id: str | None = None
    substituto_id: str
    motivo: str = Field(min_length=1)


class TrocaUpdate(BaseModel):
    status: StatusTroca


class NotificacaoCreate(BaseModel):
    usuario_id: str
    tipo: str
    mensagem: str
    referencia_id: str = ""


class NotificacaoUpdate(BaseModel):
    lida: bool = True


class HorasTrabalhadasCreate(BaseModel):
    turno_id: str
    funcionario_id: str
    data: str
    hora_entrada: str
    hora_saida: str
    total_horas: float | None = None
    atraso_minutos: int = 0


class MarcarAtrasoRequest(BaseModel):
    minutos_atraso: int = Field(gt=0)


class RegistrarHorasRequest(BaseModel):
    hora_entrada: str
    hora_saida: str
