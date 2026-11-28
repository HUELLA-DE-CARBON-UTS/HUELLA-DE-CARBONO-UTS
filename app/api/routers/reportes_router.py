from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import SesionUsuario
from app.api.dependencies.db import get_db
from app.api.dependencies.roles import requiere_permiso
from app.api.schemas.respuesta import RespuestaEstandar, ejemplo, responder, ruta
from app.services.use_cases.reportes_recorridos import ConsultarDesviaciones, ConsultarEmisionesPorVehiculo

router = APIRouter(prefix="/api/v1/reportes", tags=["MOD-06 Gestión de Combustible y Emisiones"])

SIN_SESION = {401: {"description": "No hay una sesión vigente"}}
RANGO = [{"campo": "fechaInicial", "detalle": "La fecha inicial no puede ser posterior a la fecha final"}]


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
