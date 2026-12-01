from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.exceptions.errores import DatosNoValidos
from app.services.validators.catalogo_validador import fecha, limpiar
from app.services.validators.recorrido_validador import FORMATO_FECHA_NO_VALIDO, error_placa
from app.services.validators.vehiculo_validador import normalizar_placa

TIPOS_PERIODO = ("semanal", "mensual")
MENSAJE_PARAMETROS = "Los parámetros de consulta no son válidos"


@dataclass(frozen=True)
class Periodo:
    tipo: str
    desde: date
    hasta: date
    referencia: date | None = None

    def con_horas(self) -> dict:
        return {"tipo": self.tipo, "desde": f"{self.desde.isoformat()}T00:00", "hasta": f"{self.hasta.isoformat()}T23:59"}

    def en_fechas(self) -> dict:
        return {"tipo": self.tipo, "desde": self.desde.isoformat(), "hasta": self.hasta.isoformat()}

    def anterior(self) -> "Periodo":
        return rango(self.tipo, self.desde - timedelta(days=1))


def rango(tipo: str, dia: date) -> Periodo:
    if tipo == "semanal":
        inicio = dia - timedelta(days=dia.weekday())
        return Periodo(tipo, inicio, inicio + timedelta(days=6), dia)
    return Periodo(tipo, dia.replace(day=1), dia.replace(day=monthrange(dia.year, dia.month)[1]), dia)


def validar_periodo(tipo_periodo, fecha_referencia, mensaje: str = MENSAJE_PARAMETROS) -> Periodo:
    tipo = limpiar(tipo_periodo).lower()
    if tipo not in TIPOS_PERIODO:
        raise DatosNoValidos("El tipo de periodo no es válido", [
            {"campo": "tipoPeriodo", "detalle": 'Debe ser "semanal" o "mensual"'}])
    if not limpiar(fecha_referencia):
        raise DatosNoValidos(mensaje, [{"campo": "fechaReferencia", "detalle": "La fecha de referencia es obligatoria"}])
    dia = fecha(fecha_referencia)
    if dia is None:
        raise DatosNoValidos(mensaje, [{"campo": "fechaReferencia", "detalle": FORMATO_FECHA_NO_VALIDO}])
    return rango(tipo, dia)


def validar_placa(placa) -> str | None:
    placa = normalizar_placa(placa)
    error = error_placa(placa)
    if error:
        raise DatosNoValidos(MENSAJE_PARAMETROS, [error])
    return placa or None
