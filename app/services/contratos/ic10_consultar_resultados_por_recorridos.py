from sqlalchemy.orm import Session

from app.domain.entities.recorrido import ResultadoRecorrido
from app.repositories.adapters.recorrido_repositorio_sqlalchemy import RecorridoRepositorioSQLAlchemy


def consultar_resultados_por_recorridos(db: Session, codigos: list[str]) -> dict[str, ResultadoRecorrido]:
    repositorio = RecorridoRepositorioSQLAlchemy(db)
    resultados = {codigo: repositorio.resultado_vigente(codigo) for codigo in codigos}
    return {codigo: resultado for codigo, resultado in resultados.items() if resultado is not None}
