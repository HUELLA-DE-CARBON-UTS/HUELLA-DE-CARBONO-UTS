from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.reporte import Reporte
from app.domain.value_objects.fecha import en_colombia
from app.repositories.database.modelos_reportes import ReporteModelo

CAMPOS = ("id_reporte", "tipo", "tipo_periodo", "fecha_referencia", "desde", "hasta", "fecha_generacion", "usuario",
          "filtros", "contenido")


def _reporte(modelo: ReporteModelo) -> Reporte:
    reporte = Reporte(**{campo: getattr(modelo, campo) for campo in CAMPOS})
    reporte.fecha_generacion = en_colombia(reporte.fecha_generacion)
    return reporte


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

    def buscar(self, id_reporte: str) -> Reporte | None:
        modelo = self.sesion.get(ReporteModelo, id_reporte)
        return _reporte(modelo) if modelo else None

    def listar(self, desde: date, hasta: date, tipo: str | None = None, usuario: str | None = None) -> list[Reporte]:
        reportes = [_reporte(m) for m in self.sesion.scalars(select(ReporteModelo))]
        return [r for r in reportes if desde <= r.fecha_generacion.date() <= hasta
                and (not tipo or r.tipo == tipo) and (not usuario or r.usuario == usuario)]
