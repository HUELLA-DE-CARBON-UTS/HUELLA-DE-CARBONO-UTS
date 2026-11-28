from sqlalchemy.orm import Session

from app.domain.exceptions.errores import DatosNoValidos, NoEncontrado
from app.services.contratos.ic08_consultar_resultado_recorrido import consultar_resultado_recorrido
from app.services.contratos.ic19_consultar_datos_recorridos import consultar_datos_recorridos
from app.services.use_cases.transaccion import transaccion
from app.services.validators import recorrido_validador as v
from app.services.validators.catalogo_validador import limpiar
from app.services.validators.vehiculo_validador import normalizar_placa


def _umbral(valor) -> float:
    texto = limpiar(valor)
    try:
        umbral = float(texto.replace(",", "."))
    except ValueError:
        umbral = None
    if umbral is None or umbral <= 0:
        raise DatosNoValidos("Los parámetros de consulta no son válidos", [
            {"campo": "umbral", "detalle": "El umbral debe ser un número mayor que 0"}])
    return umbral


class ConsultarDesviaciones:

    MENSAJE_503 = "No fue posible consultar los recorridos con desviación"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, fecha_inicial, fecha_final, umbral, placa=None, sede=None) -> list[dict]:
        inicio, fin = v.rango_obligatorio(fecha_inicial, fecha_final)
        umbral = _umbral(umbral)
        placa, sede = normalizar_placa(placa), limpiar(sede)
        error = v.error_placa(placa)
        if error:
            raise DatosNoValidos("Los parámetros de consulta no son válidos", [error])

        with transaccion(self.db, self.MENSAJE_503):
            filas = []
            for r in consultar_datos_recorridos(self.db, inicio, fin, placa=placa or None, sede=sede or None):
                resultado = consultar_resultado_recorrido(self.db, r.codigo)
                if resultado is None or resultado.estado_consumo != "completo" or resultado.desviacion_pct <= umbral:
                    continue
                filas.append({"codigoRecorrido": r.codigo, "placa": r.placa, "distanciaKm": resultado.distancia_km,
                              "consumoRegistradoL": resultado.consumo_registrado_l,
                              "consumoEstimadoL": resultado.consumo_estimado_l,
                              "desviacionPct": resultado.desviacion_pct})
        if not filas:
            raise NoEncontrado("Sin recorridos por encima del umbral", [
                {"campo": "umbral", "detalle": f"Ningún recorrido supera el {umbral:g} %"}])
        return sorted(filas, key=lambda f: f["desviacionPct"], reverse=True)


class ConsultarEmisionesPorVehiculo:

    MENSAJE_503 = "No fue posible consultar las emisiones por vehículo"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, fecha_inicial, fecha_final, sede=None) -> list[dict]:
        inicio, fin = v.rango_obligatorio(fecha_inicial, fecha_final)
        sede = limpiar(sede)
        with transaccion(self.db, self.MENSAJE_503):
            totales: dict[str, dict] = {}
            for r in consultar_datos_recorridos(self.db, inicio, fin, sede=sede or None):
                resultado = consultar_resultado_recorrido(self.db, r.codigo)
                if resultado is None or resultado.estado_emisiones != "completo":
                    continue
                total = totales.setdefault(r.placa, {"placa": r.placa, "recorridos": 0, "distanciaKm": 0.0,
                                                     "emisionesKgCO2": 0.0})
                total["recorridos"] += 1
                total["distanciaKm"] += resultado.distancia_km
                total["emisionesKgCO2"] += resultado.emisiones_kgco2
        if not totales:
            raise NoEncontrado("Sin recorridos en el periodo", [
                {"campo": "fechaInicial", "detalle": "No hay recorridos cerrados con emisiones en el rango"}])
        filas = []
        for total in totales.values():
            distancia, emisiones = round(total["distanciaKm"], 2), round(total["emisionesKgCO2"], 2)
            filas.append({**total, "distanciaKm": distancia, "emisionesKgCO2": emisiones,
                          "emisionesPorKm": round(emisiones / distancia, 4)})
        return sorted(filas, key=lambda f: f["emisionesKgCO2"], reverse=True)
