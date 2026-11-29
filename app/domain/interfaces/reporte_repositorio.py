from typing import Protocol

from app.domain.entities.reporte import Reporte


class ReporteRepositorio(Protocol):
    def siguiente_id(self) -> str: ...

    def guardar(self, reporte: Reporte) -> None: ...
