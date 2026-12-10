"""Resúmenes de gastos e ingresos y comparación con presupuesto."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Protocol


class MovimientoLike(Protocol):
    fecha: date
    tipo: str
    monto: int
    categoria: str


@dataclass
class LineaCategoria:
    categoria: str
    gastado: int
    presupuesto: int | None
    porcentaje_presupuesto: float | None


@dataclass
class Resumen:
    periodo: str
    ingresos: int
    gastos: int
    balance: int
    tasa_ahorro: float | None
    por_categoria: list[LineaCategoria] = field(default_factory=list)
    mensaje: str = ""


def rango_mes(periodo: str) -> tuple[date, date]:
    """'2026-12' -> (2026-12-01, 2027-01-01) (fin exclusivo)."""
    anio, mes = (int(x) for x in periodo.split("-"))
    inicio = date(anio, mes, 1)
    fin = date(anio + (mes == 12), 1 if mes == 12 else mes + 1, 1)
    return inicio, fin


def periodo_de(f: date) -> str:
    return f"{f.year:04d}-{f.month:02d}"


def meses_anteriores(periodo: str, n: int) -> list[str]:
    """Los n periodos anteriores a ``periodo`` (sin incluirlo), del más antiguo al más reciente."""
    anio, mes = (int(x) for x in periodo.split("-"))
    salida = []
    for _ in range(n):
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
        salida.append(f"{anio:04d}-{mes:02d}")
    return list(reversed(salida))


def resumir(movimientos: Iterable[MovimientoLike], periodo: str,
            presupuestos: dict[str, int] | None = None) -> Resumen:
    presupuestos = presupuestos or {}
    inicio, fin = rango_mes(periodo)
    ingresos = gastos = 0
    por_cat: dict[str, int] = defaultdict(int)
    for m in movimientos:
        if not (inicio <= m.fecha < fin):
            continue
        if m.tipo == "ingreso":
            ingresos += m.monto
        else:
            gastos += m.monto
            por_cat[m.categoria] += m.monto
    lineas = []
    for cat in sorted(set(por_cat) | set(presupuestos), key=lambda c: -por_cat.get(c, 0)):
        p = presupuestos.get(cat)
        g = por_cat.get(cat, 0)
        lineas.append(LineaCategoria(cat, g, p, round(g / p, 4) if p else None))
    balance = ingresos - gastos
    tasa = round(balance / ingresos, 4) if ingresos else None
    top = ", ".join(f"{l.categoria}" for l in lineas[:3] if l.gastado) or "sin gastos"
    mensaje = (f"En {periodo} ingresaron {ingresos:,.0f} y gastaste {gastos:,.0f} COP "
               f"(balance {balance:,.0f}). Mayores gastos: {top}.").replace(",", ".")
    return Resumen(periodo, ingresos, gastos, balance, tasa, lineas, mensaje)
