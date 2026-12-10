"""Indicadores de endeudamiento, semáforo de riesgo y simulación de pago de deudas."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Protocol

# Umbrales (ajustables). Referencias usuales de educación financiera en Colombia:
# cuotas de deuda hasta 30 % del ingreso es sano; por encima de 40 % es sobreendeudamiento.
UMBRAL_CUOTA_AMARILLO = 0.30
UMBRAL_CUOTA_ROJO = 0.40
UMBRAL_DEUDA_INGRESO_ANUAL = 0.50   # deuda sin hipoteca > 50 % del ingreso anual
UMBRAL_CONSUMO = 0.60               # > 60 % de la deuda en tarjetas/consumo/informal
TASA_ALTA_EA = 0.25                 # tasas por encima de 25 % E.A. se consideran costosas
MESES_FONDO_MINIMO = 3
MESES_FONDO_IDEAL = 6
TIPOS_CONSUMO = {"tarjeta", "consumo", "informal"}

ORDEN_NIVEL = {"verde": 0, "amarillo": 1, "rojo": 2}


class DeudaLike(Protocol):
    nombre: str
    tipo: str
    saldo: int
    tasa_ea: float
    cuota_mensual: int


@dataclass
class Alerta:
    nivel: str          # verde | amarillo | rojo
    codigo: str
    mensaje: str
    accion: str = ""


@dataclass
class Diagnostico:
    nivel: str
    ingreso_mensual: int
    cuotas_mensuales: int
    razon_cuota_ingreso: float | None
    deuda_total: int
    deuda_sin_hipoteca: int
    razon_deuda_ingreso_anual: float | None
    porcentaje_consumo: float
    meses_fondo_emergencia: float | None
    deudas_costosas: list[str]
    alertas: list[Alerta] = field(default_factory=list)
    mensaje: str = ""


def tasa_mensual(tasa_ea: float) -> float:
    """Convierte una tasa efectiva anual a efectiva mensual."""
    return (1 + tasa_ea) ** (1 / 12) - 1 if tasa_ea > 0 else 0.0


def _peor(a: str, b: str) -> str:
    return a if ORDEN_NIVEL[a] >= ORDEN_NIVEL[b] else b


def diagnosticar(
    ingreso_mensual: int,
    deudas: Iterable[DeudaLike],
    gasto_mensual_promedio: int = 0,
    ahorro_liquido: int = 0,
    balances_recientes: list[int] | None = None,
) -> Diagnostico:
    """Evalúa la salud de endeudamiento y devuelve un semáforo con alertas.

    ``balances_recientes``: ingresos - gastos de los últimos meses, del más antiguo al más reciente.
    """
    deudas = list(deudas)
    cuotas = sum(d.cuota_mensual for d in deudas)
    total = sum(d.saldo for d in deudas)
    sin_hipoteca = sum(d.saldo for d in deudas if d.tipo != "hipotecario")
    consumo = sum(d.saldo for d in deudas if d.tipo in TIPOS_CONSUMO)
    pct_consumo = consumo / total if total else 0.0
    costosas = [d.nombre for d in deudas if d.tasa_ea >= TASA_ALTA_EA and d.saldo > 0]
    alertas: list[Alerta] = []
    nivel = "verde"

    razon = cuotas / ingreso_mensual if ingreso_mensual > 0 else None
    razon_anual = sin_hipoteca / (ingreso_mensual * 12) if ingreso_mensual > 0 else None

    if ingreso_mensual <= 0:
        if cuotas > 0:
            nivel = "rojo"
            alertas.append(Alerta("rojo", "sin_ingreso", "Tienes cuotas de deuda pero no hay ingreso registrado.",
                                  "Registra tu ingreso mensual en el perfil para un diagnóstico preciso."))
    else:
        if razon >= UMBRAL_CUOTA_ROJO:
            nivel = "rojo"
            alertas.append(Alerta("rojo", "cuota_ingreso",
                                  f"Tus cuotas de deuda son el {razon:.0%} de tu ingreso (límite sano: 30 %). "
                                  "Estás en zona de sobreendeudamiento.",
                                  "No adquieras nuevas deudas; prioriza pagar las más costosas y considera "
                                  "negociar o refinanciar con tu banco (la ley de insolvencia 1564/2012 y "
                                  "los acuerdos de pago son opciones a consultar)."))
        elif razon >= UMBRAL_CUOTA_AMARILLO:
            nivel = "amarillo"
            alertas.append(Alerta("amarillo", "cuota_ingreso",
                                  f"Tus cuotas de deuda son el {razon:.0%} de tu ingreso; estás cerca del límite.",
                                  "Evita nuevos créditos y abona extra a la deuda con mayor tasa."))
        if razon_anual is not None and razon_anual > UMBRAL_DEUDA_INGRESO_ANUAL:
            nivel = _peor(nivel, "amarillo")
            alertas.append(Alerta("amarillo", "deuda_ingreso_anual",
                                  f"Tu deuda (sin vivienda) equivale al {razon_anual:.0%} de tu ingreso anual.",
                                  "Define un plan de pago con fecha objetivo."))

    if total and pct_consumo > UMBRAL_CONSUMO:
        nivel = _peor(nivel, "amarillo")
        alertas.append(Alerta("amarillo", "deuda_consumo",
                              f"El {pct_consumo:.0%} de tu deuda es de consumo/tarjetas, la más costosa.",
                              "Considera compra de cartera a una tasa menor y deja de diferir compras."))
    if costosas:
        alertas.append(Alerta("amarillo", "tasa_alta",
                              "Deudas con tasa alta (≥ 25 % E.A.): " + ", ".join(costosas) + ".",
                              "Págalas primero (método avalancha)."))
        nivel = _peor(nivel, "amarillo")
    if any(d.tipo == "informal" for d in deudas):
        nivel = "rojo"
        alertas.append(Alerta("rojo", "informal",
                              "Tienes deuda informal (tipo 'gota a gota'): tasas abusivas y riesgo personal.",
                              "Sal de ella primero; busca un microcrédito formal o apoyo de tu caja de "
                              "compensación."))

    meses_fondo = None
    if gasto_mensual_promedio > 0:
        meses_fondo = ahorro_liquido / gasto_mensual_promedio
        if meses_fondo < 1:
            nivel = _peor(nivel, "amarillo")
            alertas.append(Alerta("amarillo", "fondo_emergencia",
                                  "Tu ahorro disponible no cubre ni un mes de gastos.",
                                  "Antes de invertir, construye un fondo de emergencia de 3 a 6 meses."))
        elif meses_fondo < MESES_FONDO_MINIMO:
            alertas.append(Alerta("amarillo", "fondo_emergencia",
                                  f"Tu fondo de emergencia cubre {meses_fondo:.1f} meses (meta: 3 a 6).",
                                  "Destina parte del ahorro mensual a completarlo."))

    if balances_recientes and len(balances_recientes) >= 2 and all(b < 0 for b in balances_recientes[-2:]):
        nivel = "rojo"
        alertas.append(Alerta("rojo", "deficit",
                              "Gastaste más de lo que ganaste los últimos 2 meses.",
                              "Revisa el resumen por categoría y recorta gastos no esenciales."))

    mensajes = {
        "verde": "Tu nivel de endeudamiento es saludable.",
        "amarillo": "Atención: tu endeudamiento requiere cuidado.",
        "rojo": "Alerta: hay señales de sobreendeudamiento.",
    }
    return Diagnostico(
        nivel=nivel, ingreso_mensual=ingreso_mensual, cuotas_mensuales=cuotas,
        razon_cuota_ingreso=round(razon, 4) if razon is not None else None,
        deuda_total=total, deuda_sin_hipoteca=sin_hipoteca,
        razon_deuda_ingreso_anual=round(razon_anual, 4) if razon_anual is not None else None,
        porcentaje_consumo=round(pct_consumo, 4),
        meses_fondo_emergencia=round(meses_fondo, 2) if meses_fondo is not None else None,
        deudas_costosas=costosas, alertas=alertas, mensaje=mensajes[nivel],
    )


# --------------------------------------------------------------------------- simulación


@dataclass
class ResultadoPlan:
    estrategia: str
    meses: int | None
    intereses_totales: int
    orden_pago: list[str]
    pagable: bool
    mensaje: str


def simular_pago(deudas: Iterable[DeudaLike], pago_extra_mensual: int = 0,
                 estrategia: str = "avalancha", max_meses: int = 600) -> ResultadoPlan:
    """Simula el pago de todas las deudas.

    - avalancha: el dinero extra va a la deuda de mayor tasa (ahorra más intereses).
    - bola_de_nieve: va a la de menor saldo (motiva con victorias rápidas).
    Las cuotas de deudas ya pagadas se suman al pago extra (efecto bola de nieve).
    """
    deudas = list(deudas)
    saldo = {i: float(d.saldo) for i, d in enumerate(deudas) if d.saldo > 0}
    if not saldo:
        return ResultadoPlan(estrategia, 0, 0, [], True, "No tienes deudas registradas.")
    presupuesto = sum(d.cuota_mensual for d in deudas if d.saldo > 0) + max(pago_extra_mensual, 0)
    intereses, mes, orden = 0.0, 0, []

    def prioridad(i: int):
        d = deudas[i]
        return (-d.tasa_ea, saldo[i]) if estrategia == "avalancha" else (saldo[i], -d.tasa_ea)

    while saldo and mes < max_meses:
        mes += 1
        for i in saldo:
            interes = saldo[i] * tasa_mensual(deudas[i].tasa_ea)
            saldo[i] += interes
            intereses += interes
        disponible = float(presupuesto)
        # 1) cuotas mínimas
        for i in sorted(saldo, key=prioridad):
            pago = min(deudas[i].cuota_mensual, saldo[i], disponible)
            saldo[i] -= pago
            disponible -= pago
        # 2) excedente a la deuda prioritaria
        for i in sorted(saldo, key=prioridad):
            if disponible <= 0:
                break
            pago = min(saldo[i], disponible)
            saldo[i] -= pago
            disponible -= pago
        for i in [i for i, s in saldo.items() if s < 1]:
            orden.append(deudas[i].nombre)
            del saldo[i]

    pagable = not saldo
    nombre = "avalancha" if estrategia == "avalancha" else "bola de nieve"
    if pagable:
        anios = mes / 12
        msg = f"Con el método {nombre} saldarías todo en {mes} meses (~{anios:.1f} años)."
    else:
        msg = ("Con los pagos actuales las deudas no se terminan de pagar: las cuotas no cubren los "
               "intereses. Necesitas aumentar el pago o renegociar.")
    return ResultadoPlan(estrategia, mes if pagable else None, round(intereses), orden, pagable, msg)


def comparar_estrategias(deudas: Iterable[DeudaLike], pago_extra_mensual: int = 0) -> dict:
    deudas = list(deudas)
    av = simular_pago(deudas, pago_extra_mensual, "avalancha")
    bn = simular_pago(deudas, pago_extra_mensual, "bola_de_nieve")
    ahorro = bn.intereses_totales - av.intereses_totales
    if av.orden_pago == bn.orden_pago:
        return {"avalancha": av, "bola_de_nieve": bn, "recomendada": "avalancha", "ahorro_intereses_avalancha": 0,
                "mensaje": "En tu caso ambos métodos coinciden: paga primero " + (av.orden_pago[0] if av.orden_pago
                           else "la deuda más cara") + " y luego pasa esa cuota a la siguiente."}
    recomendada = "avalancha" if ahorro > 0 or not bn.pagable else "bola_de_nieve"
    return {
        "avalancha": av,
        "bola_de_nieve": bn,
        "recomendada": recomendada,
        "ahorro_intereses_avalancha": max(ahorro, 0),
        "mensaje": (f"Recomendado: {'avalancha' if recomendada == 'avalancha' else 'bola de nieve'}. "
                    + (f"Ahorras {ahorro:,.0f} COP en intereses frente a bola de nieve.".replace(",", ".")
                       if ahorro > 0 else "Ambos métodos cuestan casi lo mismo; elige el que te motive más.")),
    }
