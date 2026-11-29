from fastapi import APIRouter, Body, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import SesionUsuario
from app.api.dependencies.db import get_db
from app.api.dependencies.roles import requiere_permiso
from app.api.schemas.reporte import ReporteConsolidadoEntrada, ReporteEmisionesSedeEntrada, RankingEficienciaEntrada
from app.api.schemas.respuesta import RespuestaEstandar, ejemplo, responder, ruta
from app.services.use_cases.indicadores import (
    CalcularIndicadoresConsumo, CalcularIndicadoresEmisiones, CalcularIndicadoresSedes, CalcularIndicadoresVehiculos,
    CompararPeriodos)
from app.services.use_cases.reportes_generados import (
    ConsultarReporte, ConsultarReportes, GenerarRankingEficiencia, GenerarReporteConsolidado,
    GenerarReporteEmisionesSede)
from app.services.use_cases.reportes_recorridos import ConsultarDesviaciones, ConsultarEmisionesPorVehiculo

router = APIRouter(prefix="/api/v1/reportes", tags=["MOD-06 Gestión de Combustible y Emisiones"])

SIN_SESION = {401: {"description": "No hay una sesión vigente"}}
RANGO = [{"campo": "fechaInicial", "detalle": "La fecha inicial no puede ser posterior a la fecha final"}]
INDICADORES = ["MOD-07 Indicadores y Reportes"]
TIPO_PERIODO = Query(None, description='"semanal" o "mensual"')
FECHA_REFERENCIA = Query(None, description="Fecha que pertenece al periodo (AAAA-MM-DD)")
PERIODO_NO_VALIDO = [{"campo": "tipoPeriodo", "detalle": 'Debe ser "semanal" o "mensual"'}]
SEMANA = {"tipo": "semanal", "desde": "2026-11-16T00:00", "hasta": "2026-11-22T23:59"}
SEMANA_FECHAS = {"tipo": "semanal", "desde": "2026-11-16", "hasta": "2026-11-22"}
VACIA = {"tipo": "semanal", "desde": "2026-12-21T00:00", "hasta": "2026-12-27T23:59"}


def _sin_permiso(funcionalidad: str, mensaje: str) -> dict:
    return ejemplo(403, mensaje, None, [
        {"campo": "sesion", "detalle": f"El rol no tiene autorizada la operación {funcionalidad}"}], funcionalidad)


@router.get(
    "/desviaciones",
    summary="HU-50 Identificar los recorridos cuyo sobreconsumo supera un porcentaje",
    description="Toma los recorridos «cerrados» del rango con cálculo de consumo realizado (IC-19) y retorna los que "
                "tienen una desviación mayor que el umbral, de mayor a menor desviación. Filtros opcionales por placa "
                "o sede. Requiere el permiso FUN-50 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-50", ConsultarDesviaciones.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta de desviaciones exitosa", [
            {"codigoRecorrido": "REC-0152", "placa": "TTK-482", "distanciaKm": 400, "consumoRegistradoL": 55.0,
             "consumoEstimadoL": 50.0, "desviacionPct": 10.0}], None, "FUN-50"),
        **SIN_SESION,
        403: _sin_permiso("FUN-50", "No tiene permiso para consultar las desviaciones"),
        404: ejemplo(404, "Sin recorridos por encima del umbral", None,
                     [{"campo": "umbral", "detalle": "Ningún recorrido supera el 15 %"}], "FUN-50"),
        422: ejemplo(422, "El rango de fechas no es válido", None, RANGO, "FUN-50"),
        503: {"description": ConsultarDesviaciones.MENSAJE_503},
    },
)
def consultar_desviaciones(
    fechaInicial: str | None = Query(None, description="Fecha inicial (AAAA-MM-DD)"),
    fechaFinal: str | None = Query(None, description="Fecha final (AAAA-MM-DD)"),
    umbral: str | None = Query(None, description="Porcentaje de desviación, mayor que 0"),
    placa: str | None = Query(None, description="Placa del vehículo (AAA-000)"),
    sede: str | None = Query(None, description="Nombre o identificador (SED-XX) de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-50", "No tiene permiso para consultar las desviaciones")),
    db: Session = Depends(get_db),
):
    datos = ConsultarDesviaciones(db).ejecutar(fechaInicial, fechaFinal, umbral, placa, sede)
    return responder(200, "Consulta de desviaciones exitosa", datos, funcionalidad="FUN-50")


@router.get(
    "/emisiones-vehiculo",
    summary="HU-54 Consultar las emisiones acumuladas de cada vehículo en un periodo",
    description="Suma por placa las emisiones y la distancia de los recorridos «cerrados» del rango con emisiones "
                "calculadas (IC-19), calcula las emisiones por kilómetro y ordena de mayor a menor emisión. Filtro "
                "opcional por sede. Requiere el permiso FUN-54 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-54", ConsultarEmisionesPorVehiculo.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta de emisiones por vehículo exitosa", [
            {"placa": "TTK-482", "recorridos": 1, "distanciaKm": 400, "emisionesKgCO2": 143.0, "emisionesPorKm": 0.3575},
            {"placa": "WFN-731", "recorridos": 1, "distanciaKm": 250, "emisionesKgCO2": 78.0, "emisionesPorKm": 0.312}],
            None, "FUN-54"),
        **SIN_SESION,
        403: _sin_permiso("FUN-54", "No tiene permiso para consultar las emisiones por vehículo"),
        404: ejemplo(404, "Sin recorridos en el periodo", None,
                     [{"campo": "fechaInicial", "detalle": "No hay recorridos cerrados con emisiones en el rango"}],
                     "FUN-54"),
        422: ejemplo(422, "El rango de fechas no es válido", None, RANGO, "FUN-54"),
        503: {"description": ConsultarEmisionesPorVehiculo.MENSAJE_503},
    },
)
def consultar_emisiones_por_vehiculo(
    fechaInicial: str | None = Query(None, description="Fecha inicial (AAAA-MM-DD)"),
    fechaFinal: str | None = Query(None, description="Fecha final (AAAA-MM-DD)"),
    sede: str | None = Query(None, description="Nombre o identificador (SED-XX) de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso(
        "FUN-54", "No tiene permiso para consultar las emisiones por vehículo")),
    db: Session = Depends(get_db),
):
    datos = ConsultarEmisionesPorVehiculo(db).ejecutar(fechaInicial, fechaFinal, sede)
    return responder(200, "Consulta de emisiones por vehículo exitosa", datos, funcionalidad="FUN-54")


def _periodo_no_valido(funcionalidad: str) -> dict:
    return ejemplo(422, "El tipo de periodo no es válido", None, PERIODO_NO_VALIDO, funcionalidad)


def _con_ejemplos(*ejemplos: tuple[str, dict]) -> dict:
    return {"description": ejemplos[0][0], "content": {"application/json": {"examples": {
        nombre: {"summary": nombre, "value": e["content"]["application/json"]["example"]} for nombre, e in ejemplos}}}}


@router.get(
    "/indicadores/consumo",
    tags=INDICADORES,
    summary="HU-56 Calcular los indicadores de consumo de una semana o un mes",
    description="Toma la semana (lunes a domingo) o el mes calendario que contiene la fecha de referencia y calcula, "
                "con los recorridos «cerrados» del periodo (IC-09 e IC-10), el número de recorridos, la distancia, el "
                "consumo registrado y estimado, el consumo promedio por recorrido, la eficiencia en L/km y la "
                "desviación. Sin recorridos, los indicadores quedan en 0. Filtros opcionales por placa o sede. "
                "Requiere el permiso FUN-56 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-56", CalcularIndicadoresConsumo.MENSAJE_503),
    responses={
        200: _con_ejemplos(
            ("Indicadores de consumo calculados", ejemplo(200, "Indicadores de consumo calculados", {
                "periodo": SEMANA, "numeroRecorridos": 3, "distanciaTotalKm": 830, "consumoTotalRegistradoL": 102.6,
                "consumoTotalEstimadoL": 98.35, "consumoPromedioPorRecorridoL": 34.2, "eficienciaLkm": 0.1236,
                "desviacionPct": 4.32}, None, "FUN-56")),
            ("Sin recorridos en el periodo", ejemplo(200, "Sin recorridos en el periodo", {
                "periodo": VACIA, "numeroRecorridos": 0, "distanciaTotalKm": 0, "consumoTotalRegistradoL": 0,
                "consumoTotalEstimadoL": 0, "consumoPromedioPorRecorridoL": 0, "eficienciaLkm": 0,
                "desviacionPct": 0}, None, "FUN-56"))),
        **SIN_SESION,
        403: _sin_permiso("FUN-56", "No tiene permiso para calcular los indicadores de consumo"),
        422: _periodo_no_valido("FUN-56"),
        503: {"description": CalcularIndicadoresConsumo.MENSAJE_503},
    },
)
def calcular_indicadores_consumo(
    tipoPeriodo: str | None = TIPO_PERIODO,
    fechaReferencia: str | None = FECHA_REFERENCIA,
    placa: str | None = Query(None, description="Placa del vehículo (AAA-000)"),
    sede: str | None = Query(None, description="Nombre o identificador (SED-XX) de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso(
        "FUN-56", "No tiene permiso para calcular los indicadores de consumo")),
    db: Session = Depends(get_db),
):
    mensaje, datos = CalcularIndicadoresConsumo(db).ejecutar(tipoPeriodo, fechaReferencia, placa, sede)
    return responder(200, mensaje, datos, funcionalidad="FUN-56")


@router.get(
    "/indicadores/emisiones",
    tags=INDICADORES,
    summary="HU-57 Calcular los indicadores de emisiones de una semana o un mes",
    description="Con la misma regla de periodo de HU-56, toma los recorridos «cerrados» con emisiones calculadas "
                "(IC-09 e IC-10) y calcula las emisiones totales, el promedio por recorrido y las emisiones por "
                "kilómetro. Sin recorridos, los indicadores quedan en 0. Filtros opcionales por placa o sede. "
                "Requiere el permiso FUN-57 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-57", CalcularIndicadoresEmisiones.MENSAJE_503),
    responses={
        200: _con_ejemplos(
            ("Indicadores de emisiones calculados", ejemplo(200, "Indicadores de emisiones calculados", {
                "periodo": SEMANA, "numeroRecorridos": 3, "emisionesTotalesKgCO2": 266.76,
                "promedioPorRecorridoKgCO2": 88.92, "emisionesPorKm": 0.3214}, None, "FUN-57")),
            ("Sin recorridos en el periodo", ejemplo(200, "Sin recorridos en el periodo", {
                "periodo": VACIA, "numeroRecorridos": 0, "emisionesTotalesKgCO2": 0, "promedioPorRecorridoKgCO2": 0,
                "emisionesPorKm": 0}, None, "FUN-57"))),
        **SIN_SESION,
        403: _sin_permiso("FUN-57", "No tiene permiso para calcular los indicadores de emisiones"),
        422: _periodo_no_valido("FUN-57"),
        503: {"description": CalcularIndicadoresEmisiones.MENSAJE_503},
    },
)
def calcular_indicadores_emisiones(
    tipoPeriodo: str | None = TIPO_PERIODO,
    fechaReferencia: str | None = FECHA_REFERENCIA,
    placa: str | None = Query(None, description="Placa del vehículo (AAA-000)"),
    sede: str | None = Query(None, description="Nombre o identificador (SED-XX) de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso(
        "FUN-57", "No tiene permiso para calcular los indicadores de emisiones")),
    db: Session = Depends(get_db),
):
    mensaje, datos = CalcularIndicadoresEmisiones(db).ejecutar(tipoPeriodo, fechaReferencia, placa, sede)
    return responder(200, mensaje, datos, funcionalidad="FUN-57")


@router.get(
    "/indicadores/vehiculos",
    tags=INDICADORES,
    summary="HU-58 Calcular los indicadores de cada vehículo en un periodo",
    description="Agrupa por placa los recorridos «cerrados» del periodo (IC-09 e IC-10) y calcula para cada vehículo "
                "los recorridos, la distancia, el consumo registrado, la eficiencia en L/km, la desviación frente al "
                "consumo estimado y las emisiones. Excluye los vehículos sin recorridos. Filtro opcional por sede. "
                "Requiere el permiso FUN-58 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-58", CalcularIndicadoresVehiculos.MENSAJE_503),
    responses={
        200: ejemplo(200, "Indicadores por vehículo calculados", {"periodo": SEMANA, "vehiculos": [
            {"placa": "TTK-482", "recorridos": 1, "distanciaKm": 400, "consumoRegistradoL": 55.0,
             "eficienciaLkm": 0.1375, "desviacionPct": 10.0, "emisionesKgCO2": 143.0},
            {"placa": "WFN-731", "recorridos": 1, "distanciaKm": 250, "consumoRegistradoL": 30.0,
             "eficienciaLkm": 0.12, "desviacionPct": -4.0, "emisionesKgCO2": 78.0}]}, None, "FUN-58"),
        **SIN_SESION,
        403: _sin_permiso("FUN-58", "No tiene permiso para calcular los indicadores por vehículo"),
        404: ejemplo(404, "Sin recorridos en el periodo", None, [{
            "campo": "periodo", "detalle": "Ningún vehículo tiene recorridos cerrados entre 2026-12-21 y 2026-12-27"}],
            "FUN-58"),
        422: _periodo_no_valido("FUN-58"),
        503: {"description": CalcularIndicadoresVehiculos.MENSAJE_503},
    },
)
def calcular_indicadores_vehiculos(
    tipoPeriodo: str | None = TIPO_PERIODO,
    fechaReferencia: str | None = FECHA_REFERENCIA,
    sede: str | None = Query(None, description="Nombre o identificador (SED-XX) de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso(
        "FUN-58", "No tiene permiso para calcular los indicadores por vehículo")),
    db: Session = Depends(get_db),
):
    datos = CalcularIndicadoresVehiculos(db).ejecutar(tipoPeriodo, fechaReferencia, sede)
    return responder(200, "Indicadores por vehículo calculados", datos, funcionalidad="FUN-58")


@router.get(
    "/indicadores/sedes",
    tags=INDICADORES,
    summary="HU-59 Calcular los indicadores de cada sede en un periodo",
    description="Asigna cada recorrido «cerrado» del periodo a la sede de su vehículo (IC-09) y calcula por sede los "
                "recorridos, la distancia, el consumo registrado, la eficiencia en L/km, las emisiones y su "
                "participación porcentual en el consumo y en las emisiones totales. Requiere el permiso FUN-59 "
                "(IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-59", CalcularIndicadoresSedes.MENSAJE_503),
    responses={
        200: ejemplo(200, "Indicadores por sede calculados", {"periodo": SEMANA, "sedes": [
            {"sede": "Bucaramanga", "recorridos": 2, "distanciaKm": 650, "consumoRegistradoL": 85.0,
             "eficienciaLkm": 0.1308, "emisionesKgCO2": 221.0, "participacionConsumoPct": 82.85,
             "participacionEmisionesPct": 82.85},
            {"sede": "Cúcuta", "recorridos": 1, "distanciaKm": 180, "consumoRegistradoL": 17.6,
             "eficienciaLkm": 0.0978, "emisionesKgCO2": 45.76, "participacionConsumoPct": 17.15,
             "participacionEmisionesPct": 17.15}]}, None, "FUN-59"),
        **SIN_SESION,
        403: _sin_permiso("FUN-59", "No tiene permiso para calcular los indicadores por sede"),
        404: ejemplo(404, "Sin recorridos en el periodo", None, [
            {"campo": "periodo", "detalle": "No hay recorridos cerrados entre 2026-12-21 y 2026-12-27"}], "FUN-59"),
        422: _periodo_no_valido("FUN-59"),
        503: {"description": CalcularIndicadoresSedes.MENSAJE_503},
    },
)
def calcular_indicadores_sedes(
    tipoPeriodo: str | None = TIPO_PERIODO,
    fechaReferencia: str | None = FECHA_REFERENCIA,
    _sesion: SesionUsuario = Depends(requiere_permiso(
        "FUN-59", "No tiene permiso para calcular los indicadores por sede")),
    db: Session = Depends(get_db),
):
    datos = CalcularIndicadoresSedes(db).ejecutar(tipoPeriodo, fechaReferencia)
    return responder(200, "Indicadores por sede calculados", datos, funcionalidad="FUN-59")


@router.get(
    "/indicadores/comparativo",
    tags=INDICADORES,
    summary="HU-60 Comparar un periodo con el inmediatamente anterior",
    description="Calcula los indicadores de HU-56 y HU-57 para el periodo de la fecha de referencia y para el periodo "
                "anterior del mismo tipo, y la variación porcentual del consumo total, la eficiencia y las emisiones. "
                "Una variación negativa en consumo o emisiones es una mejora. Si un periodo no tiene recorridos, lo "
                "informa y omite la variación. Requiere el permiso FUN-60 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-60", CompararPeriodos.MENSAJE_503),
    responses={
        200: _con_ejemplos(
            ("Comparación de periodos calculada", ejemplo(200, "Comparación de periodos calculada", {
                "periodoActual": {"desde": "2026-11-16", "hasta": "2026-11-22", "consumoTotalL": 102.6,
                                  "eficienciaLkm": 0.1236, "emisionesKgCO2": 266.76},
                "periodoAnterior": {"desde": "2026-11-09", "hasta": "2026-11-15", "consumoTotalL": 110.4,
                                    "eficienciaLkm": 0.1302, "emisionesKgCO2": 287.04},
                "variacionPct": {"consumoTotal": -7.07, "eficiencia": -5.07, "emisiones": -7.07},
                "interpretacion": "mejora en consumo y emisiones"}, None, "FUN-60")),
            ("No es posible calcular la variación", ejemplo(200, "No es posible calcular la variación", {
                "periodoActual": {"desde": "2026-11-09", "hasta": "2026-11-15", "consumoTotalL": 110.4,
                                  "eficienciaLkm": 0.1302, "emisionesKgCO2": 287.04},
                "periodoAnterior": {"desde": "2026-11-02", "hasta": "2026-11-08", "sinRecorridos": True},
                "variacionPct": None}, None, "FUN-60"))),
        **SIN_SESION,
        403: _sin_permiso("FUN-60", "No tiene permiso para comparar periodos"),
        422: _periodo_no_valido("FUN-60"),
        503: {"description": CompararPeriodos.MENSAJE_503},
    },
)
def comparar_periodos(
    tipoPeriodo: str | None = TIPO_PERIODO,
    fechaReferencia: str | None = FECHA_REFERENCIA,
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-60", "No tiene permiso para comparar periodos")),
    db: Session = Depends(get_db),
):
    mensaje, datos = CompararPeriodos(db).ejecutar(tipoPeriodo, fechaReferencia)
    return responder(200, mensaje, datos, funcionalidad="FUN-60")


@router.post(
    "/consolidado",
    tags=INDICADORES,
    summary="HU-61 Generar un reporte consolidado de consumo y emisiones por periodo",
    description="Ejecuta los cálculos de HU-56, HU-57 y HU-58 con los mismos parámetros, ordena el desglose por "
                "vehículo de menor a mayor consumo por kilómetro y guarda el reporte con su tipo, periodo, filtros, "
                "fecha de generación y usuario. Requiere el permiso FUN-61 (IC-01).",
    response_model=RespuestaEstandar, status_code=201,
    openapi_extra=ruta("FUN-61", GenerarReporteConsolidado.MENSAJE_503),
    responses={
        201: ejemplo(201, "Reporte consolidado generado", {
            "idReporte": "RPT-0031", "tipo": "consolidado", "periodo": SEMANA_FECHAS,
            "indicadoresConsumo": {"consumoTotalRegistradoL": 102.6, "eficienciaLkm": 0.1236, "desviacionPct": 4.32},
            "indicadoresEmisiones": {"emisionesTotalesKgCO2": 266.76},
            "desgloseVehiculos": ["SXR-215", "WFN-731", "TTK-482"], "generadoPor": "91234567"}, None, "FUN-61"),
        **SIN_SESION,
        403: ejemplo(403, "No tiene permiso para generar reportes", None, [{
            "campo": "sesion",
            "detalle": "El rol Coordinador de operaciones no tiene autorizada la operación FUN-61"}], "FUN-61"),
        422: _periodo_no_valido("FUN-61"),
        503: {"description": GenerarReporteConsolidado.MENSAJE_503},
    },
)
def generar_reporte_consolidado(
    entrada: ReporteConsolidadoEntrada | None = Body(None),
    sesion: SesionUsuario = Depends(requiere_permiso("FUN-61", "No tiene permiso para generar reportes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or ReporteConsolidadoEntrada()
    datos = GenerarReporteConsolidado(db).ejecutar(entrada.tipoPeriodo, entrada.fechaReferencia, entrada.placa,
                                                   entrada.sede, sesion.documento)
    return responder(201, "Reporte consolidado generado", datos, funcionalidad="FUN-61")


@router.post(
    "/ranking-eficiencia",
    tags=INDICADORES,
    summary="HU-62 Generar el ranking de eficiencia de la flota",
    description="Usa los indicadores por vehículo de HU-58, excluye los vehículos con menos recorridos que el mínimo "
                "indicado, los ordena de menor a mayor consumo por kilómetro y señala los tres mejores y los tres con "
                "mayor consumo. El reporte queda registrado. Requiere el permiso FUN-62 (IC-01).",
    response_model=RespuestaEstandar, status_code=201,
    openapi_extra=ruta("FUN-62", GenerarRankingEficiencia.MENSAJE_503),
    responses={
        201: ejemplo(201, "Ranking de eficiencia generado", {
            "idReporte": "RPT-0032", "periodo": SEMANA_FECHAS, "minimoRecorridos": 1, "ranking": [
                {"posicion": 1, "placa": "SXR-215", "eficienciaLkm": 0.0978},
                {"posicion": 2, "placa": "WFN-731", "eficienciaLkm": 0.12},
                {"posicion": 3, "placa": "TTK-482", "eficienciaLkm": 0.1375}],
            "mejores": ["SXR-215", "WFN-731", "TTK-482"], "mayorConsumo": ["TTK-482", "WFN-731", "SXR-215"]},
            None, "FUN-62"),
        **SIN_SESION,
        403: _sin_permiso("FUN-62", "No tiene permiso para generar reportes"),
        404: ejemplo(404, "No hay vehículos suficientes para el ranking", None, [
            {"campo": "minimoRecorridos", "detalle": "Ningún vehículo tiene 5 o más recorridos en el periodo"}],
            "FUN-62"),
        422: ejemplo(422, "El mínimo de recorridos no es válido", None, [
            {"campo": "minimoRecorridos", "detalle": "Debe ser un número entero mayor que 0"}], "FUN-62"),
        503: {"description": GenerarRankingEficiencia.MENSAJE_503},
    },
)
def generar_ranking_eficiencia(
    entrada: RankingEficienciaEntrada | None = Body(None),
    sesion: SesionUsuario = Depends(requiere_permiso("FUN-62", "No tiene permiso para generar reportes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or RankingEficienciaEntrada()
    datos = GenerarRankingEficiencia(db).ejecutar(entrada.tipoPeriodo, entrada.fechaReferencia, entrada.sede,
                                                  entrada.minimoRecorridos, sesion.documento)
    return responder(201, "Ranking de eficiencia generado", datos, funcionalidad="FUN-62")


@router.post(
    "/emisiones-sede",
    tags=INDICADORES,
    summary="HU-63 Generar el reporte de emisiones por sede con su participación",
    description="Usa los indicadores por sede de HU-59, calcula la participación de cada sede en las emisiones "
                "totales, ordena de mayor a menor emisión y guarda el reporte con sus parámetros, fecha y usuario. "
                "Requiere el permiso FUN-63 (IC-01).",
    response_model=RespuestaEstandar, status_code=201,
    openapi_extra=ruta("FUN-63", GenerarReporteEmisionesSede.MENSAJE_503),
    responses={
        201: ejemplo(201, "Reporte de emisiones por sede generado", {
            "idReporte": "RPT-0033", "periodo": SEMANA_FECHAS, "sedes": [
                {"sede": "Bucaramanga", "emisionesKgCO2": 221.0, "participacionPct": 82.85},
                {"sede": "Cúcuta", "emisionesKgCO2": 45.76, "participacionPct": 17.15}],
            "emisionesTotalesKgCO2": 266.76}, None, "FUN-63"),
        **SIN_SESION,
        403: _sin_permiso("FUN-63", "No tiene permiso para generar reportes"),
        404: ejemplo(404, "Sin recorridos en el periodo", None, [{
            "campo": "periodo", "detalle": "No hay recorridos cerrados con emisiones entre 2026-12-21 y 2026-12-27"}],
            "FUN-63"),
        422: _periodo_no_valido("FUN-63"),
        503: {"description": GenerarReporteEmisionesSede.MENSAJE_503},
    },
)
def generar_reporte_emisiones_sede(
    entrada: ReporteEmisionesSedeEntrada | None = Body(None),
    sesion: SesionUsuario = Depends(requiere_permiso("FUN-63", "No tiene permiso para generar reportes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or ReporteEmisionesSedeEntrada()
    datos = GenerarReporteEmisionesSede(db).ejecutar(entrada.tipoPeriodo, entrada.fechaReferencia,
                                                     sesion.documento)
    return responder(201, "Reporte de emisiones por sede generado", datos, funcionalidad="FUN-63")


@router.get(
    "",
    tags=INDICADORES,
    summary="HU-64 Consultar los reportes generados por fechas o tipo",
    description="Busca los reportes generados en el rango de fechas, con filtros opcionales por tipo («consolidado», "
                "«ranking de eficiencia» o «emisiones por sede») y por el usuario que los generó, del más reciente al "
                "más antiguo. Requiere el permiso FUN-64 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-64", ConsultarReportes.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta de reportes exitosa", [
            {"idReporte": "RPT-0033", "tipo": "emisiones por sede", "periodo": "2026-11-16 a 2026-11-22",
             "fechaGeneracion": "2026-11-23T08:20:00-05:00", "usuario": "91234567"},
            {"idReporte": "RPT-0031", "tipo": "consolidado", "periodo": "2026-11-16 a 2026-11-22",
             "fechaGeneracion": "2026-11-23T08:05:00-05:00", "usuario": "91234567"}], None, "FUN-64"),
        **SIN_SESION,
        403: _sin_permiso("FUN-64", "No tiene permiso para consultar los reportes"),
        404: ejemplo(404, "Sin reportes en el periodo", None, [
            {"campo": "fechaInicial", "detalle": "No hay reportes generados entre 2026-10-01 y 2026-10-31"}],
            "FUN-64"),
        422: ejemplo(422, "El rango de fechas no es válido", None, RANGO, "FUN-64"),
        503: {"description": ConsultarReportes.MENSAJE_503},
    },
)
def consultar_reportes(
    fechaInicial: str | None = Query(None, description="Fecha inicial (AAAA-MM-DD)"),
    fechaFinal: str | None = Query(None, description="Fecha final (AAAA-MM-DD)"),
    tipo: str | None = Query(None, description='"consolidado", "ranking de eficiencia" o "emisiones por sede"'),
    usuario: str | None = Query(None, description="Documento del usuario que generó el reporte"),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-64", "No tiene permiso para consultar los reportes")),
    db: Session = Depends(get_db),
):
    datos = ConsultarReportes(db).ejecutar(fechaInicial, fechaFinal, tipo, usuario)
    return responder(200, "Consulta de reportes exitosa", datos, funcionalidad="FUN-64")


@router.get(
    "/{idReporte}",
    tags=INDICADORES,
    summary="HU-65 Consultar el contenido de un reporte tal como se generó",
    description="Verifica que el reporte exista y retorna sus parámetros (tipo, periodo y filtros), la fecha de "
                "generación, el autor y el contenido tal como se guardó, sin recalcularlo. Requiere el permiso FUN-65 "
                "(IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-65", ConsultarReporte.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta del reporte exitosa", {
            "idReporte": "RPT-0031", "tipo": "consolidado",
            "parametros": {"tipoPeriodo": "semanal", "fechaReferencia": "2026-11-18", "filtros": {}},
            "fechaGeneracion": "2026-11-23T08:05:00-05:00", "autor": "91234567",
            "contenido": {"consumoTotalRegistradoL": 102.6, "emisionesTotalesKgCO2": 266.76},
            "nota": "Información del momento en que se generó el reporte; no se recalcula"}, None, "FUN-65"),
        400: ejemplo(400, "El identificador del reporte no es válido", None,
                     [{"campo": "idReporte", "detalle": "Debe tener el formato RPT-0000"}], "FUN-65"),
        **SIN_SESION,
        403: _sin_permiso("FUN-65", "No tiene permiso para consultar el reporte"),
        404: ejemplo(404, "Reporte no encontrado", None,
                     [{"campo": "idReporte", "detalle": "No existe el reporte RPT-9999"}], "FUN-65"),
        503: {"description": ConsultarReporte.MENSAJE_503},
    },
)
def consultar_reporte(
    idReporte: str = Path(..., description="Identificador del reporte, por ejemplo RPT-0031"),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-65", "No tiene permiso para consultar el reporte")),
    db: Session = Depends(get_db),
):
    datos = ConsultarReporte(db).ejecutar(idReporte)
    return responder(200, "Consulta del reporte exitosa", datos, funcionalidad="FUN-65")
