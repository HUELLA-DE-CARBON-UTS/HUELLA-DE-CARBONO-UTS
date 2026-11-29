from datetime import date

from sqlalchemy.orm import Session

from app.repositories.adapters.vehiculo_repositorio_sqlalchemy import VehiculoRepositorioSQLAlchemy
from app.services.contratos.ic11_consultar_sede import nombres_de_sedes
from app.services.contratos.ic19_consultar_datos_recorridos import consultar_datos_recorridos


def consultar_recorridos_cerrados(db: Session, desde: date, hasta: date, placa: str | None = None,
                                  sede: str | None = None) -> list[dict]:
    recorridos = consultar_datos_recorridos(db, desde, hasta, placa=placa, sede=sede)
    vehiculos = {v.placa: v.id_sede for v in VehiculoRepositorioSQLAlchemy(db).listar()}
    nombres = nombres_de_sedes(db, list(vehiculos.values()))
    return [{"codigoRecorrido": r.codigo, "placa": r.placa, "idSede": vehiculos.get(r.placa),
             "sede": nombres.get(vehiculos.get(r.placa), vehiculos.get(r.placa)), "fechaCierre": r.fecha_cierre}
            for r in sorted(recorridos, key=lambda r: (r.fecha_cierre, r.codigo))]
