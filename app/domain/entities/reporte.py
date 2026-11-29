from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class Reporte:
    id_reporte: str
    tipo: str
    tipo_periodo: str
    fecha_referencia: date
    desde: date
    hasta: date
    fecha_generacion: datetime
    usuario: str
    filtros: dict = field(default_factory=dict)
    contenido: dict = field(default_factory=dict)

    def periodo(self) -> str:
        return f"{self.desde.isoformat()} a {self.hasta.isoformat()}"
