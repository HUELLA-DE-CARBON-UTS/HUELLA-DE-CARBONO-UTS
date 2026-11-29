from sqlalchemy.orm import Session

from app.domain.entities.reporte import Reporte
from app.domain.exceptions.errores import DatosNoValidos, NoEncontrado
from app.domain.value_objects.fecha import ahora
from app.repositories.adapters.reporte_repositorio_sqlalchemy import ReporteRepositorioSQLAlchemy
from app.services.use_cases.indicadores import (
    filas_periodo, indicadores_consumo, indicadores_emisiones, indicadores_por_vehiculo)
from app.services.use_cases.transaccion import transaccion
from app.services.validators.catalogo_validador import limpiar, numero
from app.services.validators.periodo_validador import Periodo, validar_periodo, validar_placa

CONSOLIDADO = "consolidado"
RANKING = "ranking de eficiencia"
MENSAJE_DATOS = "Los datos del reporte no son válidos"


def registrar_reporte(db: Session, tipo: str, periodo: Periodo, filtros: dict, contenido: dict,
                      usuario: str) -> Reporte:
    repositorio = ReporteRepositorioSQLAlchemy(db)
    reporte = Reporte(id_reporte=repositorio.siguiente_id(), tipo=tipo, tipo_periodo=periodo.tipo,
                      fecha_referencia=periodo.referencia, desde=periodo.desde, hasta=periodo.hasta,
                      fecha_generacion=ahora(), usuario=usuario, filtros=filtros, contenido=contenido)
    repositorio.guardar(reporte)
    return reporte


class GenerarReporteConsolidado:

    MENSAJE_503 = "No fue posible generar el reporte consolidado"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, placa, sede, usuario: str) -> dict:
        periodo = validar_periodo(tipo_periodo, fecha_referencia, MENSAJE_DATOS)
        placa, sede = validar_placa(placa), limpiar(sede) or None
        filtros = {clave: valor for clave, valor in (("placa", placa), ("sede", sede)) if valor}
        with transaccion(self.db, self.MENSAJE_503):
            filas = filas_periodo(self.db, periodo, placa, sede)
            consumo, emisiones = indicadores_consumo(filas), indicadores_emisiones(filas)
            vehiculos = sorted(indicadores_por_vehiculo(filas), key=lambda v: (v["eficienciaLkm"], v["placa"]))
            contenido = {
                "periodo": periodo.en_fechas(),
                "indicadoresConsumo": {"consumoTotalRegistradoL": consumo["consumoTotalRegistradoL"],
                                       "eficienciaLkm": consumo["eficienciaLkm"],
                                       "desviacionPct": consumo["desviacionPct"]},
                "indicadoresEmisiones": {"emisionesTotalesKgCO2": emisiones["emisionesTotalesKgCO2"]},
                "desgloseVehiculos": [v["placa"] for v in vehiculos],
            }
            reporte = registrar_reporte(self.db, CONSOLIDADO, periodo, filtros, contenido, usuario)
            self.db.commit()
        return {"idReporte": reporte.id_reporte, "tipo": CONSOLIDADO, **contenido, "generadoPor": usuario}


def _minimo(valor) -> int:
    if valor is None or (isinstance(valor, str) and not limpiar(valor)):
        return 1
    cantidad = numero(valor)
    if cantidad is None or isinstance(valor, bool) or cantidad != int(cantidad) or cantidad < 1:
        raise DatosNoValidos("El mínimo de recorridos no es válido", [
            {"campo": "minimoRecorridos", "detalle": "Debe ser un número entero mayor que 0"}])
    return int(cantidad)


class GenerarRankingEficiencia:

    MENSAJE_503 = "No fue posible generar el ranking de eficiencia"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, sede, minimo_recorridos, usuario: str) -> dict:
        periodo = validar_periodo(tipo_periodo, fecha_referencia, MENSAJE_DATOS)
        minimo, sede = _minimo(minimo_recorridos), limpiar(sede) or None
        with transaccion(self.db, self.MENSAJE_503):
            vehiculos = [v for v in indicadores_por_vehiculo(filas_periodo(self.db, periodo, sede=sede))
                         if v["recorridos"] >= minimo]
            if not vehiculos:
                raise NoEncontrado("No hay vehículos suficientes para el ranking", [{
                    "campo": "minimoRecorridos",
                    "detalle": f"Ningún vehículo tiene {minimo} o más recorridos en el periodo"}])
            vehiculos.sort(key=lambda v: (v["eficienciaLkm"], v["placa"]))
            contenido = {
                "periodo": periodo.en_fechas(), "minimoRecorridos": minimo,
                "ranking": [{"posicion": i, "placa": v["placa"], "eficienciaLkm": v["eficienciaLkm"]}
                            for i, v in enumerate(vehiculos, 1)],
                "mejores": [v["placa"] for v in vehiculos[:3]],
                "mayorConsumo": [v["placa"] for v in reversed(vehiculos[-3:])],
            }
            filtros = {"sede": sede} if sede else {}
            reporte = registrar_reporte(self.db, RANKING, periodo, {**filtros, "minimoRecorridos": minimo},
                                        contenido, usuario)
            self.db.commit()
        return {"idReporte": reporte.id_reporte, **contenido}
