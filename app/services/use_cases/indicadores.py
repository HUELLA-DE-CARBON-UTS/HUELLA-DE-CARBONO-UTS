from sqlalchemy.orm import Session

from app.domain.exceptions.errores import NoEncontrado
from app.services.contratos.ic09_consultar_recorridos_cerrados import consultar_recorridos_cerrados
from app.services.contratos.ic10_consultar_resultados_por_recorridos import consultar_resultados_por_recorridos
from app.services.use_cases.transaccion import transaccion
from app.services.validators.catalogo_validador import limpiar
from app.services.validators.periodo_validador import Periodo, validar_periodo, validar_placa


def _division(numerador: float, denominador: float, decimales: int) -> float:
    return round(numerador / denominador, decimales) if denominador else 0


def _desviacion(registrado: float, estimado: float) -> float | None:
    return round((registrado - estimado) / estimado * 100, 2) if estimado else None


def participaciones(valores: list[float]) -> list[float]:
    total = sum(valores)
    if not total:
        return [0 for _ in valores]
    porcentajes = [round(valor / total * 100, 2) for valor in valores]
    mayor = porcentajes.index(max(porcentajes))
    porcentajes[mayor] = round(100 - sum(p for i, p in enumerate(porcentajes) if i != mayor), 2)
    return porcentajes


def filas_periodo(db: Session, periodo: Periodo, placa: str | None = None, sede: str | None = None) -> list[tuple]:
    recorridos = consultar_recorridos_cerrados(db, periodo.desde, periodo.hasta, placa=placa, sede=sede)
    resultados = consultar_resultados_por_recorridos(db, [r["codigoRecorrido"] for r in recorridos])
    return [(r, resultados[r["codigoRecorrido"]]) for r in recorridos if r["codigoRecorrido"] in resultados]


def _con_consumo(filas: list[tuple]) -> list:
    return [resultado for _, resultado in filas if resultado.estado_consumo == "completo"]


def _con_emisiones(filas: list[tuple]) -> list:
    return [resultado for _, resultado in filas if resultado.estado_emisiones == "completo"]


def indicadores_consumo(filas: list[tuple]) -> dict:
    numero = len(filas)
    distancia = sum(resultado.distancia_km for _, resultado in filas)
    registrado = sum(resultado.consumo_registrado_l for _, resultado in filas)
    calculados = _con_consumo(filas)
    estimado = sum(resultado.consumo_estimado_l for resultado in calculados)
    registrado_calculado = sum(resultado.consumo_registrado_l for resultado in calculados)
    return {
        "numeroRecorridos": numero, "distanciaTotalKm": round(distancia, 2),
        "consumoTotalRegistradoL": round(registrado, 2), "consumoTotalEstimadoL": round(estimado, 2),
        "consumoPromedioPorRecorridoL": _division(registrado, numero, 2),
        "eficienciaLkm": _division(registrado, distancia, 4),
        "desviacionPct": _desviacion(registrado_calculado, estimado) or 0,
    }


def indicadores_emisiones(filas: list[tuple]) -> dict:
    calculados = _con_emisiones(filas)
    total = sum(resultado.emisiones_kgco2 for resultado in calculados)
    distancia = sum(resultado.distancia_km for resultado in calculados)
    return {
        "numeroRecorridos": len(calculados), "emisionesTotalesKgCO2": round(total, 2),
        "promedioPorRecorridoKgCO2": _division(total, len(calculados), 2),
        "emisionesPorKm": _division(total, distancia, 4),
    }


def _agrupar(filas: list[tuple], clave: str) -> dict[str, list[tuple]]:
    grupos: dict[str, list[tuple]] = {}
    for recorrido, resultado in filas:
        grupos.setdefault(recorrido[clave], []).append((recorrido, resultado))
    return grupos


def _resumen_grupo(filas: list[tuple]) -> dict:
    distancia = sum(resultado.distancia_km for _, resultado in filas)
    consumo = sum(resultado.consumo_registrado_l for _, resultado in filas)
    calculados = _con_consumo(filas)
    return {
        "recorridos": len(filas), "distanciaKm": round(distancia, 2), "consumoRegistradoL": round(consumo, 2),
        "eficienciaLkm": _division(consumo, distancia, 4),
        "desviacionPct": _desviacion(sum(r.consumo_registrado_l for r in calculados),
                                     sum(r.consumo_estimado_l for r in calculados)),
        "emisionesKgCO2": round(sum(r.emisiones_kgco2 for r in _con_emisiones(filas)), 2),
    }


def indicadores_por_vehiculo(filas: list[tuple]) -> list[dict]:
    vehiculos = [{"placa": placa, **_resumen_grupo(grupo)} for placa, grupo in _agrupar(filas, "placa").items()]
    return sorted(vehiculos, key=lambda v: (-v["consumoRegistradoL"], v["placa"]))


def indicadores_por_sede(filas: list[tuple]) -> list[dict]:
    sedes = []
    for sede, grupo in _agrupar(filas, "sede").items():
        resumen = _resumen_grupo(grupo)
        sedes.append({"sede": sede, "recorridos": resumen["recorridos"], "distanciaKm": resumen["distanciaKm"],
                      "consumoRegistradoL": resumen["consumoRegistradoL"], "eficienciaLkm": resumen["eficienciaLkm"],
                      "emisionesKgCO2": resumen["emisionesKgCO2"]})
    sedes.sort(key=lambda s: (-s["consumoRegistradoL"], s["sede"]))
    for sede, consumo, emisiones in zip(sedes, participaciones([s["consumoRegistradoL"] for s in sedes]),
                                        participaciones([s["emisionesKgCO2"] for s in sedes])):
        sede["participacionConsumoPct"], sede["participacionEmisionesPct"] = consumo, emisiones
    return sedes


def _sin_recorridos(periodo: Periodo, detalle: str) -> NoEncontrado:
    return NoEncontrado("Sin recorridos en el periodo", [
        {"campo": "periodo", "detalle": f"{detalle} entre {periodo.desde.isoformat()} y {periodo.hasta.isoformat()}"}])


class CalcularIndicadoresConsumo:

    MENSAJE_503 = "No fue posible calcular los indicadores de consumo"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, placa=None, sede=None) -> tuple[str, dict]:
        periodo = validar_periodo(tipo_periodo, fecha_referencia)
        placa, sede = validar_placa(placa), limpiar(sede) or None
        with transaccion(self.db, self.MENSAJE_503):
            indicadores = indicadores_consumo(filas_periodo(self.db, periodo, placa, sede))
        mensaje = "Indicadores de consumo calculados" if indicadores["numeroRecorridos"] else \
            "Sin recorridos en el periodo"
        return mensaje, {"periodo": periodo.con_horas(), **indicadores}


class CalcularIndicadoresEmisiones:

    MENSAJE_503 = "No fue posible calcular los indicadores de emisiones"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, placa=None, sede=None) -> tuple[str, dict]:
        periodo = validar_periodo(tipo_periodo, fecha_referencia)
        placa, sede = validar_placa(placa), limpiar(sede) or None
        with transaccion(self.db, self.MENSAJE_503):
            indicadores = indicadores_emisiones(filas_periodo(self.db, periodo, placa, sede))
        mensaje = "Indicadores de emisiones calculados" if indicadores["numeroRecorridos"] else \
            "Sin recorridos en el periodo"
        return mensaje, {"periodo": periodo.con_horas(), **indicadores}


class CalcularIndicadoresVehiculos:

    MENSAJE_503 = "No fue posible calcular los indicadores por vehículo"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia, sede=None) -> dict:
        periodo = validar_periodo(tipo_periodo, fecha_referencia)
        sede = limpiar(sede) or None
        with transaccion(self.db, self.MENSAJE_503):
            vehiculos = indicadores_por_vehiculo(filas_periodo(self.db, periodo, sede=sede))
        if not vehiculos:
            raise _sin_recorridos(periodo, "Ningún vehículo tiene recorridos cerrados")
        return {"periodo": periodo.con_horas(), "vehiculos": vehiculos}


class CalcularIndicadoresSedes:

    MENSAJE_503 = "No fue posible calcular los indicadores por sede"

    def __init__(self, db: Session):
        self.db = db

    def ejecutar(self, tipo_periodo, fecha_referencia) -> dict:
        periodo = validar_periodo(tipo_periodo, fecha_referencia)
        with transaccion(self.db, self.MENSAJE_503):
            sedes = indicadores_por_sede(filas_periodo(self.db, periodo))
        if not sedes:
            raise _sin_recorridos(periodo, "No hay recorridos cerrados")
        return {"periodo": periodo.con_horas(), "sedes": sedes}


def _variacion(actual: float, anterior: float) -> float | None:
    return round((actual - anterior) / anterior * 100, 2) if anterior else None


def _interpretar(consumo: float | None, emisiones: float | None) -> str:
    def sentido(valor):
        if valor is None or valor == 0:
            return "sin variación"
        return "mejora" if valor < 0 else "aumento"
    consumo, emisiones = sentido(consumo), sentido(emisiones)
    if consumo == emisiones:
        return f"{consumo} en consumo y emisiones"
    return f"{consumo} en consumo y {emisiones} en emisiones"


class CompararPeriodos:

    MENSAJE_503 = "No fue posible comparar los periodos"

    def __init__(self, db: Session):
        self.db = db

    def _bloque(self, periodo: Periodo) -> dict:
        filas = filas_periodo(self.db, periodo)
        fechas = {"desde": periodo.desde.isoformat(), "hasta": periodo.hasta.isoformat()}
        if not filas:
            return {**fechas, "sinRecorridos": True}
        consumo, emisiones = indicadores_consumo(filas), indicadores_emisiones(filas)
        return {**fechas, "consumoTotalL": consumo["consumoTotalRegistradoL"], "eficienciaLkm": consumo["eficienciaLkm"],
                "emisionesKgCO2": emisiones["emisionesTotalesKgCO2"]}

    def ejecutar(self, tipo_periodo, fecha_referencia) -> tuple[str, dict]:
        periodo = validar_periodo(tipo_periodo, fecha_referencia)
        with transaccion(self.db, self.MENSAJE_503):
            actual, anterior = self._bloque(periodo), self._bloque(periodo.anterior())
        if actual.get("sinRecorridos") or anterior.get("sinRecorridos"):
            return "No es posible calcular la variación", {
                "periodoActual": actual, "periodoAnterior": anterior, "variacionPct": None}
        variacion = {"consumoTotal": _variacion(actual["consumoTotalL"], anterior["consumoTotalL"]),
                     "eficiencia": _variacion(actual["eficienciaLkm"], anterior["eficienciaLkm"]),
                     "emisiones": _variacion(actual["emisionesKgCO2"], anterior["emisionesKgCO2"])}
        return "Comparación de periodos calculada", {
            "periodoActual": actual, "periodoAnterior": anterior, "variacionPct": variacion,
            "interpretacion": _interpretar(variacion["consumoTotal"], variacion["emisiones"])}
