from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.reporte import Reporte
from app.repositories.database.modelos_reportes import ReporteModelo

CAMPOS = ("id_reporte", "tipo", "tipo_periodo", "fecha_referencia", "desde", "hasta", "fecha_generacion", "usuario",
          "filtros", "contenido")


class ReporteRepositorioSQLAlchemy:
    def __init__(self, sesion: Session):
        self.sesion = sesion

    def siguiente_id(self) -> str:
        ids = self.sesion.scalars(select(ReporteModelo.id_reporte)).all()
        mayor = max((int(i.split("-")[1]) for i in ids), default=0)
        return f"RPT-{mayor + 1:04d}"

    def guardar(self, reporte: Reporte) -> None:
        self.sesion.add(ReporteModelo(**{campo: getattr(reporte, campo) for campo in CAMPOS}))
        self.sesion.flush()
