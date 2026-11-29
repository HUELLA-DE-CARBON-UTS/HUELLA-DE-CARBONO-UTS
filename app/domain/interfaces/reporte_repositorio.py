from datetime import date
from typing import Protocol

from app.domain.entities.reporte import Reporte


class ReporteRepositorio(Protocol):
    def siguiente_id(self) -> str: ...

    def guardar(self, reporte: Reporte) -> None: ...

    def buscar(self, id_reporte: str) -> Reporte | None: ...

    def listar(self, desde: date, hasta: date, tipo: str | None = None, usuario: str | None = None) -> list[Reporte]: ...
