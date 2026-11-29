from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.repositories.database.conexion import Base


class ReporteModelo(Base):
    __tablename__ = "reportes"

    id_reporte: Mapped[str] = mapped_column(String(12), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30))
    tipo_periodo: Mapped[str] = mapped_column(String(10))
    fecha_referencia: Mapped[date] = mapped_column(Date)
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    filtros: Mapped[dict] = mapped_column(JSON)
    contenido: Mapped[dict] = mapped_column(JSON)
    fecha_generacion: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usuario: Mapped[str] = mapped_column(String(20))
