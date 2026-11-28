from fastapi import APIRouter, Body, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import SesionUsuario
from app.api.dependencies.db import get_db
from app.api.dependencies.roles import requiere_permiso
from app.api.schemas.parametrizacion import ActualizacionSedeEntrada, InactivacionSedeEntrada, SedeEntrada
from app.api.schemas.respuesta import RespuestaEstandar, ejemplo, responder, ruta
from app.repositories.adapters.sede_repositorio_sqlalchemy import SedeRepositorioSQLAlchemy
from app.services.use_cases.gestion_sedes import ActualizarSede, ConsultarRecursosSede, ConsultarSedes, InactivarSede
from app.services.use_cases.registrar_sede import RegistrarSede
from app.services.mappers import api

router = APIRouter(prefix="/api/v1", tags=["MOD-03 Parametrización"])

SIN_SESION = {401: {"description": "No hay una sesión vigente"}}


@router.post(
    "/sedes",
    summary="HU-16 Registrar una nueva sede",
    description="Registra una sede con su nombre, ciudad, dirección y responsable. La sede queda en estado "
                "«activa» con su fecha de creación. No se permiten dos sedes con el mismo nombre en la misma "
                "ciudad. Requiere el permiso FUN-16 (IC-01).",
    response_model=RespuestaEstandar, status_code=201,
    openapi_extra=ruta("FUN-16", "No fue posible registrar la sede"),
    responses={
        201: ejemplo(201, "Sede registrada correctamente", {
            "idSede": "SED-05", "nombre": "Barranquilla", "ciudad": "Barranquilla",
            "direccion": "Calle 30 # 1-25, zona industrial", "responsable": "Carolina Herrera Pérez",
            "estado": "activa"}, None, "FUN-16"),
        **SIN_SESION,
        403: {"description": "El rol de la sesión no tiene el permiso FUN-16"},
        409: ejemplo(409, "Ya existe una sede con ese nombre en la ciudad", None,
                     [{"campo": "nombre", "detalle": "La sede Barranquilla ya está registrada en Barranquilla"}], "FUN-16"),
        422: {"description": "Falta un campo obligatorio o supera su longitud"},
        503: {"description": "No fue posible registrar la sede"},
    },
)
def registrar_sede(
    entrada: SedeEntrada | None = Body(None),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-16", "No tiene permiso para registrar sedes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or SedeEntrada()
    sede = RegistrarSede(SedeRepositorioSQLAlchemy(db)).ejecutar(
        entrada.nombre, entrada.ciudad, entrada.direccion, entrada.responsable)
    datos = {
        "idSede": sede.id_sede, "nombre": sede.nombre, "ciudad": sede.ciudad,
        "direccion": sede.direccion, "responsable": sede.responsable, "estado": api.estado(sede.estado),
    }
    return responder(201, "Sede registrada correctamente", datos, funcionalidad="FUN-16")


@router.get(
    "/sedes",
    summary="HU-19 Consultar el listado de sedes por ciudad o estado",
    description="Retorna las sedes ordenadas por ciudad y nombre. Los filtros de ciudad y estado son opcionales. "
                "Requiere el permiso FUN-19 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-19", ConsultarSedes.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta de sedes exitosa", [
            {"idSede": "SED-01", "nombre": "Bucaramanga", "ciudad": "Bucaramanga",
             "responsable": "Sergio Díaz Mantilla", "estado": "activa"}], None, "FUN-19"),
        **SIN_SESION,
        403: ejemplo(403, "No tiene permiso para consultar las sedes", None,
                     [{"campo": "sesion", "detalle": "El rol no tiene autorizada la operación FUN-19"}], "FUN-19"),
        404: ejemplo(404, "Sin resultados", None, [{"campo": "ciudad", "detalle": "No hay sedes registradas en Pasto"}],
                     "FUN-19"),
        422: {"description": 'El estado debe ser "activa" o "inactiva"'},
        503: {"description": ConsultarSedes.MENSAJE_503},
    },
)
def consultar_sedes(
    ciudad: str | None = Query(None),
    estado: str | None = Query(None, description='"activa" o "inactiva"'),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-19", "No tiene permiso para consultar las sedes")),
    db: Session = Depends(get_db),
):
    datos = ConsultarSedes(db).ejecutar(ciudad, estado)
    return responder(200, "Consulta de sedes exitosa", datos, funcionalidad="FUN-19")


@router.patch(
    "/sedes/{idSede}",
    summary="HU-17 Actualizar la dirección, ciudad o responsable de una sede",
    description="Modifica solo los campos enviados de una sede activa (nombre, ciudad, dirección o responsable), "
                "sin dejarlos vacíos, y registra los valores anteriores con fecha y responsable. "
                "Requiere el permiso FUN-17 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-17", ActualizarSede.MENSAJE_503),
    responses={
        200: ejemplo(200, "Sede actualizada correctamente", {
            "idSede": "SED-02", "nombre": "Cúcuta", "direccionAnterior": "Av. 7 # 12-40",
            "direccionNueva": "Anillo vial occidental, bodega 14", "responsable": "Mauricio Contreras Ibáñez"},
            None, "FUN-17"),
        **SIN_SESION,
        403: {"description": "El rol de la sesión no tiene el permiso FUN-17"},
        404: ejemplo(404, "Sede no encontrada", None,
                     [{"campo": "idSede", "detalle": "No existe una sede activa con el identificador SED-09"}], "FUN-17"),
        409: ejemplo(409, "Ya existe una sede con ese nombre en la ciudad", None,
                     [{"campo": "nombre", "detalle": "El nombre Bucaramanga ya lo usa otra sede de la ciudad"}], "FUN-17"),
        422: {"description": "Un campo modificado quedó vacío"},
        503: {"description": ActualizarSede.MENSAJE_503},
    },
)
def actualizar_sede(
    idSede: str = Path(..., description="Identificador de la sede, por ejemplo SED-02"),
    entrada: ActualizacionSedeEntrada | None = Body(None),
    sesion: SesionUsuario = Depends(requiere_permiso("FUN-17", "No tiene permiso para actualizar sedes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or ActualizacionSedeEntrada()
    cambios = {"nombre": entrada.nombre, "ciudad": entrada.ciudad, "direccion": entrada.direccion,
               "responsable": entrada.responsable}
    datos = ActualizarSede(db).ejecutar(idSede, cambios, sesion.documento)
    return responder(200, "Sede actualizada correctamente", datos, funcionalidad="FUN-17")


def _sin_permiso(funcionalidad: str, mensaje: str) -> dict:
    return ejemplo(403, mensaje, None, [
        {"campo": "sesion", "detalle": f"El rol no tiene autorizada la operación {funcionalidad}"}], funcionalidad)


@router.get(
    "/sedes/{idSede}/recursos",
    summary="HU-20 Consultar una sede con los usuarios y vehículos que tiene asignados",
    description="Recibe el identificador o el nombre de la sede, verifica que exista y retorna sus usuarios (IC-15) y "
                "vehículos (IC-16) con su estado, junto con el total de usuarios y vehículos activos. Requiere el "
                "permiso FUN-20 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-20", ConsultarRecursosSede.MENSAJE_503),
    responses={
        200: ejemplo(200, "Consulta de recursos de la sede exitosa", {
            "idSede": "SED-01", "nombre": "Bucaramanga",
            "usuarios": [{"documento": "1098765432", "estado": "activo"}],
            "vehiculos": [{"placa": "TTK-482", "estado": "disponible"}, {"placa": "SXR-215", "estado": "asignado"}],
            "usuariosActivos": 1, "vehiculosActivos": 2}, None, "FUN-20"),
        400: ejemplo(400, "El identificador de la sede no es válido", None,
                     [{"campo": "idSede", "detalle": "Debe tener el formato SED-XX"}], "FUN-20"),
        **SIN_SESION,
        403: _sin_permiso("FUN-20", "No tiene permiso para consultar la sede"),
        404: ejemplo(404, "Sede no encontrada", None,
                     [{"campo": "idSede", "detalle": "No existe una sede con el identificador SED-09"}], "FUN-20"),
        503: {"description": ConsultarRecursosSede.MENSAJE_503},
    },
)
def consultar_recursos_sede(
    idSede: str = Path(..., description="Identificador (SED-XX) o nombre de la sede"),
    _sesion: SesionUsuario = Depends(requiere_permiso("FUN-20", "No tiene permiso para consultar la sede")),
    db: Session = Depends(get_db),
):
    datos = ConsultarRecursosSede(db).ejecutar(idSede)
    return responder(200, "Consulta de recursos de la sede exitosa", datos, funcionalidad="FUN-20")


@router.patch(
    "/sedes/{idSede}/estado",
    summary="HU-18 Inactivar una sede sin usuarios ni vehículos activos",
    description="Verifica que la sede exista y esté activa y que no tenga usuarios (IC-15) ni vehículos (IC-16) "
                "activos; si los tiene, indica cuántos. Cambia el estado a «inactiva» y guarda el motivo, la fecha y "
                "el responsable. Requiere el permiso FUN-18 (IC-01).",
    response_model=RespuestaEstandar, openapi_extra=ruta("FUN-18", InactivarSede.MENSAJE_503),
    responses={
        200: ejemplo(200, "Sede inactivada correctamente", {
            "idSede": "SED-04", "nombre": "Cali", "estado": "inactiva",
            "motivo": "Cierre de la operación en el suroccidente"}, None, "FUN-18"),
        **SIN_SESION,
        403: _sin_permiso("FUN-18", "No tiene permiso para inactivar sedes"),
        404: ejemplo(404, "Sede no encontrada", None,
                     [{"campo": "idSede", "detalle": "No existe una sede activa con el identificador SED-09"}],
                     "FUN-18"),
        409: ejemplo(409, "La sede tiene recursos activos asignados", None, [
            {"campo": "idSede", "detalle": "La sede SED-03 tiene 2 usuarios activos y 5 vehículos activos"}],
            "FUN-18"),
        422: ejemplo(422, "Los datos de la inactivación no son válidos", None,
                     [{"campo": "motivo", "detalle": "El motivo es obligatorio"}], "FUN-18"),
        503: {"description": InactivarSede.MENSAJE_503},
    },
)
def inactivar_sede(
    idSede: str = Path(..., description="Identificador de la sede, por ejemplo SED-04"),
    entrada: InactivacionSedeEntrada | None = Body(None),
    sesion: SesionUsuario = Depends(requiere_permiso("FUN-18", "No tiene permiso para inactivar sedes")),
    db: Session = Depends(get_db),
):
    entrada = entrada or InactivacionSedeEntrada()
    datos = InactivarSede(db).ejecutar(idSede, entrada.motivo, sesion.documento)
    return responder(200, "Sede inactivada correctamente", datos, funcionalidad="FUN-18")
