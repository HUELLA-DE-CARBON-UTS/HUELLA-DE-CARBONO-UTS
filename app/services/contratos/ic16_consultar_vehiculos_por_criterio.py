from sqlalchemy.orm import Session

from app.domain.entities.vehiculo import Vehiculo
from app.repositories.adapters.vehiculo_repositorio_sqlalchemy import VehiculoRepositorioSQLAlchemy
from app.services.contratos.ic11_consultar_sede import ids_de_sede


def placas_de_sede(db: Session, sede: str) -> set[str]:
    sedes = set(ids_de_sede(db, sede))
    return {v.placa for v in VehiculoRepositorioSQLAlchemy(db).listar() if v.id_sede in sedes}


def vehiculos_de_sede(db: Session, id_sede: str) -> list[Vehiculo]:
    return sorted((v for v in VehiculoRepositorioSQLAlchemy(db).listar() if v.id_sede == id_sede),
                  key=lambda v: v.placa)


def es_activo(vehiculo: Vehiculo) -> bool:
    return vehiculo.estado != "fuera_de_servicio"


def placas_activas_con(db: Session, id_tipo: str | None = None, id_combustible: str | None = None) -> list[str]:
    repositorio = VehiculoRepositorioSQLAlchemy(db)
    placas = []
    for vehiculo in repositorio.listar():
        ficha = repositorio.ficha_abierta(vehiculo.placa)
        if not es_activo(vehiculo) or ficha is None:
            continue
        if id_tipo not in (None, ficha.id_tipo) or id_combustible not in (None, ficha.id_combustible):
            continue
        placas.append(vehiculo.placa)
    return placas
