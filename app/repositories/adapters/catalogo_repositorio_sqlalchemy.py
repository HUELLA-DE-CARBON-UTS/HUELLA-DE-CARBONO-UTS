from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.catalogo import ElementoCatalogo, Factor
from app.domain.value_objects.fecha import ahora
from app.repositories.database.modelos_catalogo import (
    CombustibleModelo, FactorConsumoModelo, FactorEmisionModelo, TipoVehiculoModelo)


@dataclass(frozen=True)
class Configuracion:
    modelo: type
    columna_id: str
    modelo_factor: type
    prefijo: str
    con_fuente: bool


TIPOS_VEHICULO = Configuracion(TipoVehiculoModelo, "id_tipo", FactorConsumoModelo, "TV", False)
COMBUSTIBLES = Configuracion(CombustibleModelo, "id_combustible", FactorEmisionModelo, "CB", True)


class CatalogoRepositorioSQLAlchemy:
    def __init__(self, sesion: Session, configuracion: Configuracion):
        self.sesion = sesion
        self.c = configuracion

    def _id(self, modelo):
        return getattr(modelo, self.c.columna_id)

    def _elemento(self, modelo) -> ElementoCatalogo:
        return ElementoCatalogo(id=self._id(modelo), nombre=modelo.nombre, descripcion=modelo.descripcion,
                                estado=modelo.estado)

    def _factor(self, modelo) -> Factor:
        return Factor(valor=modelo.valor, vigente_desde=modelo.vigente_desde, vigente_hasta=modelo.vigente_hasta,
                      responsable=modelo.responsable, fuente=getattr(modelo, "fuente", None), id=modelo.id)

    def _columna_factor(self):
        return getattr(self.c.modelo_factor, self.c.columna_id)

    def buscar_por_nombre(self, nombre: str) -> ElementoCatalogo | None:
        modelo = self.sesion.scalar(select(self.c.modelo).where(func.lower(self.c.modelo.nombre) == nombre.lower()))
        return self._elemento(modelo) if modelo else None

    def buscar(self, identificador: str) -> ElementoCatalogo | None:
        modelo = self.sesion.get(self.c.modelo, identificador)
        return self._elemento(modelo) if modelo else None

    def listar(self, estado: str | None = None) -> list[ElementoCatalogo]:
        consulta = select(self.c.modelo).order_by(getattr(self.c.modelo, self.c.columna_id))
        if estado:
            consulta = consulta.where(self.c.modelo.estado == estado)
        return [self._elemento(m) for m in self.sesion.scalars(consulta)]

    def siguiente_id(self) -> str:
        ids = self.sesion.scalars(select(getattr(self.c.modelo, self.c.columna_id))).all()
        mayor = max((int(i.split("-")[1]) for i in ids), default=0)
        return f"{self.c.prefijo}-{mayor + 1:02d}"

    def guardar(self, elemento: ElementoCatalogo, factor: Factor) -> None:
        self.sesion.add(self.c.modelo(**{self.c.columna_id: elemento.id}, nombre=elemento.nombre,
                                      descripcion=elemento.descripcion, estado=elemento.estado,
                                      fecha_creacion=ahora(), responsable=factor.responsable))
        self.sesion.flush()
        self.agregar_factor(elemento.id, factor)

    def factores(self, identificador: str) -> list[Factor]:
        consulta = (select(self.c.modelo_factor).where(self._columna_factor() == identificador)
                    .order_by(self.c.modelo_factor.vigente_desde.desc()))
        return [self._factor(m) for m in self.sesion.scalars(consulta)]

    def factor_abierto(self, identificador: str) -> Factor | None:
        modelo = self.sesion.scalar(select(self.c.modelo_factor).where(
            self._columna_factor() == identificador, self.c.modelo_factor.vigente_hasta.is_(None)))
        return self._factor(modelo) if modelo else None

    def cerrar_factor(self, factor: Factor, hasta: date) -> None:
        modelo = self.sesion.get(self.c.modelo_factor, factor.id)
        modelo.vigente_hasta = hasta
        self.sesion.flush()

    def agregar_factor(self, identificador: str, factor: Factor) -> None:
        datos = {self.c.columna_id: identificador, "valor": factor.valor, "vigente_desde": factor.vigente_desde,
                 "vigente_hasta": None, "responsable": factor.responsable, "fecha_registro": ahora()}
        if self.c.con_fuente:
            datos["fuente"] = factor.fuente or ""
        self.sesion.add(self.c.modelo_factor(**datos))
        self.sesion.flush()

    def cambiar_estado(self, identificador: str, estado: str) -> None:
        self.sesion.get(self.c.modelo, identificador).estado = estado
        self.sesion.flush()
