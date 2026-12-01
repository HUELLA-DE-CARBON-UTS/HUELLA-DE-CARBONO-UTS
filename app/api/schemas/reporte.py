from typing import Any

from pydantic import BaseModel, Field


class ReporteConsolidadoEntrada(BaseModel):
    tipoPeriodo: str | None = Field(None, description='"semanal" o "mensual"')
    fechaReferencia: str | None = Field(None, description="Fecha que pertenece al periodo (AAAA-MM-DD)")
    placa: str | None = Field(None, description="Filtro opcional por placa (AAA-000)")
    sede: str | None = Field(None, description="Filtro opcional por nombre o identificador (SED-XX) de la sede")

    model_config = {"json_schema_extra": {"examples": [{"tipoPeriodo": "semanal", "fechaReferencia": "2026-11-18"}]}}


class RankingEficienciaEntrada(BaseModel):
    tipoPeriodo: str | None = Field(None, description='"semanal" o "mensual"')
    fechaReferencia: str | None = Field(None, description="Fecha que pertenece al periodo (AAAA-MM-DD)")
    sede: str | None = Field(None, description="Filtro opcional por nombre o identificador (SED-XX) de la sede")
    minimoRecorridos: Any = Field(None, description="Recorridos mínimos para entrar al ranking, entero mayor que 0")

    model_config = {"json_schema_extra": {"examples": [{
        "tipoPeriodo": "semanal", "fechaReferencia": "2026-11-18", "minimoRecorridos": 1}]}}


class ReporteEmisionesSedeEntrada(BaseModel):
    tipoPeriodo: str | None = Field(None, description='"semanal" o "mensual"')
    fechaReferencia: str | None = Field(None, description="Fecha que pertenece al periodo (AAAA-MM-DD)")

    model_config = {"json_schema_extra": {"examples": [{"tipoPeriodo": "semanal", "fechaReferencia": "2026-11-18"}]}}
