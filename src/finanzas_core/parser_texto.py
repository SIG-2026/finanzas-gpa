"""Interpreta frases en español colombiano para registrar movimientos.

Ejemplos que entiende::

    "registra 45.000 en mercado"            -> gasto 45 000, Alimentación, hoy
    "45 mil de taxi ayer"                   -> gasto 45 000, Transporte, ayer
    "20 lucas almuerzo"                     -> gasto 20 000, Alimentación
    "1,2 millones arriendo el 5 de marzo"   -> gasto 1 200 000, Vivienda
    "me pagaron el salario 3.500.000"       -> ingreso 3 500 000, Salario
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .categorias import clasificar, normalizar

MULTIPLICADORES = {
    "mil": 1_000, "k": 1_000, "luca": 1_000, "lucas": 1_000,
    "millon": 1_000_000, "millones": 1_000_000, "palo": 1_000_000, "palos": 1_000_000,
    "mm": 1_000_000, "m": 1_000_000,
}
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}
PALABRAS_INGRESO = ("me pagaron", "recibi", "ingreso", "salario", "sueldo", "nomina", "quincena",
                    "honorarios", "me consignaron", "gane", "cobre", "prima", "dividendo", "rendimiento")

_RE_MONTO = re.compile(
    r"(?<![\w/])\$?\s*(\d+(?:[.,]\d+)*)\s*(mil|k|lucas?|millones|millon|palos?|mm|m)?(?![\w/])"
)
_RE_FECHA_NUM = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
_RE_FECHA_TXT = re.compile(r"\b(?:el\s+)?(\d{1,2})\s+de\s+([a-z]+)(?:\s+de\s+(\d{4}))?\b")


class ErrorInterpretacion(ValueError):
    """No se encontró un monto en el texto."""


@dataclass
class MovimientoInterpretado:
    monto: int
    tipo: str
    categoria: str
    fecha: date
    descripcion: str
    advertencias: list[str] = field(default_factory=list)


def convertir_numero(cifra: str, multiplicador: str | None = None) -> float:
    """Convierte '45.000', '1,5', '1.500.000,50' según convenciones colombianas."""
    if "." in cifra and "," in cifra:
        # El último separador es el decimal.
        if cifra.rfind(",") > cifra.rfind("."):
            entero, dec = cifra.replace(".", "").split(",", 1)
        else:
            entero, dec = cifra.replace(",", "").split(".", 1)
        return float(f"{entero}.{dec}")
    for sep in (".", ","):
        if sep in cifra:
            partes = cifra.split(sep)
            if all(len(p) == 3 for p in partes[1:]) and not (multiplicador and len(partes) == 2):
                return float("".join(partes))  # separador de miles
            if len(partes) == 2:
                return float(f"{partes[0]}.{partes[1]}")  # separador decimal
            return float("".join(partes))
    return float(cifra)


def _extraer_monto(t: str) -> tuple[int, tuple[int, int]] | None:
    candidatos = []
    for m in _RE_MONTO.finditer(t):
        mult = m.group(2)
        valor = convertir_numero(m.group(1), mult) * MULTIPLICADORES.get(mult or "", 1)
        candidatos.append((m, valor, mult))
    if not candidatos:
        return None
    # Preferir cifras con multiplicador o >= 1000 (evita tomar el "5" de "el 5 de marzo").
    candidatos.sort(key=lambda c: (c[2] is not None or c[1] >= 1000, c[1]), reverse=True)
    m, valor, _ = candidatos[0]
    return round(valor), m.span()


def _extraer_fecha(t: str, hoy: date) -> tuple[date, tuple[int, int] | None, list[str]]:
    avisos: list[str] = []
    if re.search(r"\bantier\b|\banteayer\b", t):
        return hoy - timedelta(days=2), None, avisos
    if re.search(r"\bayer\b", t):
        return hoy - timedelta(days=1), None, avisos
    m = _RE_FECHA_TXT.search(t)
    if m and m.group(2) in MESES:
        anio = int(m.group(3)) if m.group(3) else hoy.year
        try:
            f = date(anio, MESES[m.group(2)], int(m.group(1)))
            if f > hoy and not m.group(3):
                f = f.replace(year=f.year - 1)
            return f, m.span(), avisos
        except ValueError:
            avisos.append("La fecha indicada no es válida; se usó la de hoy.")
    m = _RE_FECHA_NUM.search(t)
    if m:
        anio = m.group(3)
        anio_i = hoy.year if not anio else (2000 + int(anio) if len(anio) == 2 else int(anio))
        try:
            f = date(anio_i, int(m.group(2)), int(m.group(1)))
            if f > hoy and not anio:
                f = f.replace(year=f.year - 1)
            return f, m.span(), avisos
        except ValueError:
            avisos.append("La fecha indicada no es válida; se usó la de hoy.")
    return hoy, None, avisos


def interpretar(texto: str, hoy: date | None = None) -> MovimientoInterpretado:
    hoy = hoy or date.today()
    t = normalizar(texto)
    fecha, span_fecha, avisos = _extraer_fecha(t, hoy)
    # Quitar la fecha antes de buscar el monto para no confundir "5/03" con una cifra.
    t_sin_fecha = t
    if span_fecha:
        t_sin_fecha = t[: span_fecha[0]] + " " * (span_fecha[1] - span_fecha[0]) + t[span_fecha[1]:]
    hallado = _extraer_monto(t_sin_fecha)
    if not hallado:
        raise ErrorInterpretacion("No encontré el valor. Ejemplo: 'registra 45.000 en mercado'.")
    monto, _ = hallado
    if monto <= 0:
        raise ErrorInterpretacion("El valor debe ser mayor que cero.")
    tipo = "ingreso" if any(re.search(rf"\b{p}\b", t) for p in PALABRAS_INGRESO) else "gasto"
    categoria = clasificar(t, tipo)
    if categoria in ("Otros", "Otros ingresos"):
        avisos.append("No reconocí la categoría; quedó como '%s'. Puedes corregirla." % categoria)
    if monto < 100:
        avisos.append("El valor es muy bajo (¿faltó 'mil'?). Revísalo antes de guardar.")
    descripcion = re.sub(r"^\s*(registra(r)?|anota(r)?|apunta(r)?|gaste|pague|compre)\s+", "", texto.strip(),
                         flags=re.IGNORECASE)
    return MovimientoInterpretado(monto=monto, tipo=tipo, categoria=categoria, fecha=fecha,
                                  descripcion=descripcion[:250], advertencias=avisos)
