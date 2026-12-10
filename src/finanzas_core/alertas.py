"""Motor de alertas: combina presupuesto, flujo de caja y endeudamiento."""
from __future__ import annotations

from .endeudamiento import ORDEN_NIVEL, Alerta, Diagnostico
from .gastos import Resumen


def alertas_presupuesto(resumen: Resumen) -> list[Alerta]:
    salida = []
    for l in resumen.por_categoria:
        if l.porcentaje_presupuesto is None:
            continue
        if l.porcentaje_presupuesto > 1:
            salida.append(Alerta("rojo", "presupuesto_excedido",
                                 f"Superaste el presupuesto de {l.categoria} ({l.porcentaje_presupuesto:.0%}).",
                                 f"Frena los gastos de {l.categoria} lo que queda del mes."))
        elif l.porcentaje_presupuesto >= 0.9:
            salida.append(Alerta("amarillo", "presupuesto_cerca",
                                 f"Vas en el {l.porcentaje_presupuesto:.0%} del presupuesto de {l.categoria}.",
                                 "Te queda poco margen en esta categoría."))
    return salida


def alertas_flujo(resumen: Resumen) -> list[Alerta]:
    if resumen.ingresos and resumen.gastos > resumen.ingresos:
        return [Alerta("rojo", "gasto_mayor_ingreso",
                       "Este mes llevas más gastos que ingresos.",
                       "Evita pagar el faltante con tarjeta de crédito; ajusta gastos variables.")]
    if resumen.tasa_ahorro is not None and resumen.tasa_ahorro < 0.10 and resumen.ingresos:
        return [Alerta("amarillo", "ahorro_bajo",
                       f"Tu tasa de ahorro del mes es {resumen.tasa_ahorro:.0%} (meta mínima: 10 %).",
                       "Programa una transferencia automática a ahorro el día de pago.")]
    return []


def generar(resumen: Resumen, diagnostico: Diagnostico) -> list[Alerta]:
    """Todas las alertas, las más graves primero y sin duplicar códigos."""
    vistas, salida = set(), []
    for a in [*diagnostico.alertas, *alertas_flujo(resumen), *alertas_presupuesto(resumen)]:
        clave = (a.codigo, a.mensaje)
        if clave not in vistas:
            vistas.add(clave)
            salida.append(a)
    return sorted(salida, key=lambda a: -ORDEN_NIVEL[a.nivel])
