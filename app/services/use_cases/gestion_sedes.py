import re
import unicodedata

from app.domain.exceptions.errores import Conflicto, DatosNoValidos, NoEncontrado, SolicitudIncorrecta
from app.repositories.adapters.historial_repositorio_sqlalchemy import HistorialRepositorioSQLAlchemy
from app.repositories.adapters.sede_repositorio_sqlalchemy import SedeRepositorioSQLAlchemy
from app.services.contratos.ic11_consultar_sede import consultar_sede
from app.services.contratos.ic15_consultar_usuarios_por_sede import consultar_usuarios_por_sede
from app.services.contratos.ic16_consultar_vehiculos_por_criterio import es_activo, vehiculos_de_sede
from app.services.mappers import api
from app.services.use_cases.transaccion import transaccion
from app.services.validators import sede_validador
from app.services.validators.vehiculo_validador import estado_api

ESTADOS_SEDE = ("activa", "inactiva")
FORMATO_ID_SEDE = re.compile(r"^SED-\d+$", re.IGNORECASE)


def _orden(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


class ActualizarSede:

    MENSAJE_503 = "No fue posible actualizar la sede"

    def __init__(self, db):
        self.db = db
        self.sedes = SedeRepositorioSQLAlchemy(db)

    def ejecutar(self, id_sede: str, cambios: dict[str, str | None], responsable: str) -> dict:
        id_sede = id_sede.strip().upper()
        enviados = {campo: sede_validador.limpiar(valor) for campo, valor in cambios.items() if valor is not None}
        if not enviados:
            raise DatosNoValidos("Los datos de la sede no son válidos", [
                {"campo": "datos", "detalle": "Debe indicar al menos un dato para modificar"}])
        errores = []
        for campo, valor in enviados.items():
            maximo = sede_validador.CAMPOS[campo][1]
            if not valor:
                errores.append({"campo": sede_validador.CAMPOS_API[campo], "detalle": "El campo modificado no puede quedar vacío"})
            elif len(valor) > maximo:
                errores.append({"campo": sede_validador.CAMPOS_API[campo], "detalle": f"El campo no puede superar {maximo} caracteres"})
        if errores:
            raise DatosNoValidos("Los datos de la sede no son válidos", errores)

        with transaccion(self.db, self.MENSAJE_503):
            sede = self.sedes.buscar_por_id(id_sede)
            if sede is None or sede.estado != "activa":
                raise NoEncontrado("Sede no encontrada", [
                    {"campo": "idSede", "detalle": f"No existe una sede activa con el identificador {id_sede}"}])
            nombre = enviados.get("nombre", sede.nombre)
            ciudad = enviados.get("ciudad", sede.ciudad)
            if ("nombre" in enviados or "ciudad" in enviados) and self.sedes.existe_en_ciudad(nombre, ciudad, id_sede):
                raise Conflicto("Ya existe una sede con ese nombre en la ciudad", [
                    {"campo": "nombre", "detalle": f"El nombre {nombre} ya lo usa otra sede de la ciudad"}])

            direccion_anterior = sede.direccion
            historial = HistorialRepositorioSQLAlchemy(self.db)
            for campo, valor in enviados.items():
                anterior = getattr(sede, campo)
                if valor != anterior:
                    historial.registrar("sede", id_sede, campo, anterior, valor, responsable)
                    setattr(sede, campo, valor)
            sede = self.sedes.actualizar(sede)
            self.db.commit()

        return {"idSede": sede.id_sede, "nombre": sede.nombre, "direccionAnterior": direccion_anterior,
                "direccionNueva": sede.direccion, "responsable": sede.responsable}


class ConsultarSedes:

    MENSAJE_503 = "No fue posible consultar las sedes"

    def __init__(self, db):
        self.db = db

    def ejecutar(self, ciudad: str | None = None, estado: str | None = None) -> list[dict]:
        ciudad = sede_validador.limpiar(ciudad) or None
        estado = sede_validador.limpiar(estado).lower() or None
        if estado and estado not in ESTADOS_SEDE:
            raise DatosNoValidos("Los criterios de consulta no son válidos", [
                {"campo": "estado", "detalle": 'El estado debe ser "activa" o "inactiva"'}])
        estado = api.estado_interno(estado, femenino=True) if estado else None

        with transaccion(self.db, self.MENSAJE_503):
            sedes = SedeRepositorioSQLAlchemy(self.db).listar(ciudad, estado)
        if not sedes:
            if ciudad:
                detalle = f"No hay sedes registradas en {ciudad}" + (f" en estado {estado}" if estado else "")
                raise NoEncontrado("Sin resultados", [{"campo": "ciudad", "detalle": detalle}])
            detalle = f"No hay sedes en estado {estado}" if estado else "No hay sedes registradas"
            raise NoEncontrado("Sin resultados", [{"campo": "estado", "detalle": detalle}])
        sedes = sorted(sedes, key=lambda s: (_orden(s.ciudad), _orden(s.nombre)))
        return [{"idSede": s.id_sede, "nombre": s.nombre, "ciudad": s.ciudad, "responsable": s.responsable,
                 "estado": api.estado(s.estado)} for s in sedes]


def _cantidad(numero: int, singular: str, plural: str) -> str:
    return f"{numero} {singular if numero == 1 else plural}"


class ConsultarRecursosSede:

    MENSAJE_503 = "No fue posible consultar los recursos de la sede"

    def __init__(self, db):
        self.db = db

    def ejecutar(self, referencia: str) -> dict:
        referencia = sede_validador.limpiar(referencia)
        if not referencia or (any(c.isdigit() for c in referencia) and not FORMATO_ID_SEDE.match(referencia)):
            raise SolicitudIncorrecta("El identificador de la sede no es válido", [
                {"campo": "idSede", "detalle": "Debe tener el formato SED-XX"}])
        with transaccion(self.db, self.MENSAJE_503):
            info = consultar_sede(self.db, referencia)
            if not info["existe"]:
                raise NoEncontrado("Sede no encontrada", [
                    {"campo": "idSede", "detalle": f"No existe una sede con el identificador {referencia.upper()}"}])
            if info.get("ambigua"):
                raise DatosNoValidos("La sede no es válida", [{
                    "campo": "idSede",
                    "detalle": f"Hay varias sedes llamadas {referencia}; indique su identificador (SED-XX)"}])
            usuarios = consultar_usuarios_por_sede(self.db, info["idSede"])
            vehiculos = vehiculos_de_sede(self.db, info["idSede"])
        return {
            "idSede": info["idSede"], "nombre": info["nombre"],
            "usuarios": [{"documento": u.documento, "estado": u.estado} for u in usuarios],
            "vehiculos": [{"placa": v.placa, "estado": estado_api(v.estado)} for v in vehiculos],
            "usuariosActivos": sum(1 for u in usuarios if u.estado == "activo"),
            "vehiculosActivos": sum(1 for v in vehiculos if es_activo(v)),
        }


class InactivarSede:

    MENSAJE_503 = "No fue posible inactivar la sede"

    def __init__(self, db):
        self.db = db
        self.sedes = SedeRepositorioSQLAlchemy(db)

    def ejecutar(self, id_sede: str, motivo: str | None, responsable: str) -> dict:
        id_sede = sede_validador.limpiar(id_sede).upper()
        motivo = sede_validador.limpiar(motivo)
        if not motivo:
            raise DatosNoValidos("Los datos de la inactivación no son válidos", [
                {"campo": "motivo", "detalle": "El motivo es obligatorio"}])
        with transaccion(self.db, self.MENSAJE_503):
            sede = self.sedes.buscar_por_id(id_sede)
            if sede is None or sede.estado != "activa":
                raise NoEncontrado("Sede no encontrada", [
                    {"campo": "idSede", "detalle": f"No existe una sede activa con el identificador {id_sede}"}])
            usuarios = sum(1 for u in consultar_usuarios_por_sede(self.db, id_sede) if u.estado == "activo")
            vehiculos = sum(1 for v in vehiculos_de_sede(self.db, id_sede) if es_activo(v))
            if usuarios or vehiculos:
                partes = [_cantidad(usuarios, "usuario activo", "usuarios activos") if usuarios else "",
                          _cantidad(vehiculos, "vehículo activo", "vehículos activos") if vehiculos else ""]
                raise Conflicto("La sede tiene recursos activos asignados", [
                    {"campo": "idSede", "detalle": f"La sede {id_sede} tiene {' y '.join(p for p in partes if p)}"}])
            sede.estado = "inactiva"
            HistorialRepositorioSQLAlchemy(self.db).registrar("sede", id_sede, "estado", "activa", "inactiva",
                                                              responsable, motivo)
            self.sedes.actualizar(sede)
            self.db.commit()
        return {"idSede": sede.id_sede, "nombre": sede.nombre, "estado": "inactiva", "motivo": motivo}
