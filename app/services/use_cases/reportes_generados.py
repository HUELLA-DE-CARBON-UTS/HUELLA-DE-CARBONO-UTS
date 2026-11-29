import re

from sqlalchemy.orm import Session

from app.domain.entities.reporte import Reporte
from app.domain.exceptions.errores import DatosNoValidos, NoEncontrado, SolicitudIncorrecta
from app.domain.value_objects.fecha import ahora
from app.repositories.adapters.reporte_repositorio_sqlalchemy import ReporteRepositorioSQLAlchemy
from app.services.use_cases.indicadores import (
    filas_periodo, indicadores_consumo, indicadores_emisiones, indicadores_por_sede, indicadores_por_vehiculo,
    participaciones)
from app.services.use_cases.transaccion import transaccion
from app.services.validators.catalogo_validador import limpiar, numero
from app.services.validators.periodo_validador import Periodo, validar_periodo, validar_placa
from app.services.validators.recorrido_validador import rango_obligatorio

CONSOLIDADO = "consolidado"
RANKING = "ranking de eficiencia"
EMISIONES_SEDE = "emisiones por sede"
TIPOS_REPORTE = (CONSOLIDADO, RANKING, EMISIONES_SEDE)
FORMATO_ID_REPORTE = re.compile(r"^RPT-\d{4,}$")
MENSAJE_DATOS = "Los datos del reporte no son válidos"
NOTA = "Información del momento en que se generó el reporte; no se recalcula"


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


class GenerarReporteEmisionesSede:

    MENSAJE_503 = "No fue posible generar el reporte de emisiones por sede"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, usuario: str) -> dict:
        periodo = validar_periodo(tipo_periodo, fecha_referencia, MENSAJE_DATOS)
        with transaccion(self.db, self.MENSAJE_503):
            sedes = [s for s in indicadores_por_sede(filas_periodo(self.db, periodo)) if s["emisionesKgCO2"] > 0]
            if not sedes:
                raise NoEncontrado("Sin recorridos en el periodo", [{
                    "campo": "periodo",
                    "detalle": f"No hay recorridos cerrados con emisiones entre {periodo.desde.isoformat()} y "
                               f"{periodo.hasta.isoformat()}"}])
            sedes.sort(key=lambda s: (-s["emisionesKgCO2"], s["sede"]))
            porcentajes = participaciones([s["emisionesKgCO2"] for s in sedes])
            contenido = {
                "periodo": periodo.en_fechas(),
                "sedes": [{"sede": s["sede"], "emisionesKgCO2": s["emisionesKgCO2"], "participacionPct": p}
                          for s, p in zip(sedes, porcentajes)],
                "emisionesTotalesKgCO2": round(sum(s["emisionesKgCO2"] for s in sedes), 2),
            }
            reporte = registrar_reporte(self.db, EMISIONES_SEDE, periodo, {}, contenido, usuario)
            self.db.commit()
        return {"idReporte": reporte.id_reporte, **contenido}


class ConsultarReportes:

    MENSAJE_503 = "No fue posible consultar los reportes generados"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, fecha_inicial, fecha_final, tipo=None, usuario=None) -> list[dict]:
        inicio, fin = rango_obligatorio(fecha_inicial, fecha_final)
        tipo, usuario = limpiar(tipo).lower() or None, limpiar(usuario) or None
        if tipo and tipo not in TIPOS_REPORTE:
            raise DatosNoValidos("Los parámetros de consulta no son válidos", [{
                "campo": "tipo",
                "detalle": 'El tipo debe ser "consolidado", "ranking de eficiencia" o "emisiones por sede"'}])
        with transaccion(self.db, self.MENSAJE_503):
            reportes = ReporteRepositorioSQLAlchemy(self.db).listar(inicio, fin, tipo, usuario)
        if not reportes:
            raise NoEncontrado("Sin reportes en el periodo", [{
                "campo": "fechaInicial",
                "detalle": f"No hay reportes generados entre {inicio.isoformat()} y {fin.isoformat()}"}])
        reportes.sort(key=lambda r: (r.fecha_generacion, r.id_reporte), reverse=True)
        return [{"idReporte": r.id_reporte, "tipo": r.tipo, "periodo": r.periodo(),
                 "fechaGeneracion": r.fecha_generacion.isoformat(), "usuario": r.usuario} for r in reportes]


class ConsultarReporte:

    MENSAJE_503 = "No fue posible consultar el reporte"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, id_reporte) -> dict:
        id_reporte = limpiar(id_reporte).upper()
        if not FORMATO_ID_REPORTE.match(id_reporte):
            raise SolicitudIncorrecta("El identificador del reporte no es válido", [
                {"campo": "idReporte", "detalle": "Debe tener el formato RPT-0000"}])
        with transaccion(self.db, self.MENSAJE_503):
            reporte = ReporteRepositorioSQLAlchemy(self.db).buscar(id_reporte)
        if reporte is None:
            raise NoEncontrado("Reporte no encontrado", [
                {"campo": "idReporte", "detalle": f"No existe el reporte {id_reporte}"}])
        parametros = {"tipoPeriodo": reporte.tipo_periodo, "fechaReferencia": reporte.fecha_referencia.isoformat(),
                      "filtros": reporte.filtros}
        return {"idReporte": reporte.id_reporte, "tipo": reporte.tipo, "parametros": parametros,
                "fechaGeneracion": reporte.fecha_generacion.isoformat(), "autor": reporte.usuario,
                "contenido": reporte.contenido, "nota": NOTA}
