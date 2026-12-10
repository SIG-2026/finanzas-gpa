"""Plan de ahorro e inversión diversificada (contenido educativo, Colombia).

La app NO ejecuta inversiones ni mueve dinero. Los portafolios son ilustrativos.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from .endeudamiento import MESES_FONDO_IDEAL, MESES_FONDO_MINIMO, TASA_ALTA_EA, Diagnostico

AVISO_LEGAL = (
    "Información educativa y general, no es asesoría financiera personalizada ni una recomendación "
    "de compra de productos específicos. Antes de invertir, consulta un asesor vigilado por la "
    "Superintendencia Financiera de Colombia y revisa el reglamento y riesgos de cada producto."
)


@dataclass(frozen=True)
class ClaseActivo:
    nombre: str
    descripcion: str
    riesgo: str      # bajo | medio | alto
    liquidez: str    # alta | media | baja


ACTIVOS = {
    "cuenta_alto_rendimiento": ClaseActivo(
        "Cuenta de ahorro de alto rendimiento / FIC a la vista",
        "Para el fondo de emergencia: disponible de inmediato, rentabilidad modesta.", "bajo", "alta"),
    "cdt": ClaseActivo(
        "CDT (escalonados a 3, 6 y 12 meses)",
        "Renta fija con tasa pactada; protegido por Fogafín hasta el límite vigente.", "bajo", "media"),
    "fic_renta_fija": ClaseActivo(
        "Fondo de inversión colectiva de renta fija",
        "Diversifica en bonos y TES; rentabilidad variable, liquidez según el reglamento.", "medio", "media"),
    "pension_voluntaria": ClaseActivo(
        "Pensión voluntaria / cuenta AFC",
        "Beneficio tributario (renta exenta con límites de ley); ideal para metas de largo plazo.",
        "medio", "baja"),
    "renta_variable_local": ClaseActivo(
        "Acciones / ETF colombianos (bvc)",
        "Participación en empresas locales; alta volatilidad, horizonte mayor a 5 años.", "alto", "media"),
    "renta_variable_global": ClaseActivo(
        "ETF o fondos globales (p. ej. índices amplios internacionales)",
        "Diversificación internacional y en dólares; volatilidad y riesgo cambiario.", "alto", "media"),
}

PORTAFOLIOS: dict[str, dict[str, int]] = {
    "conservador": {"cdt": 40, "fic_renta_fija": 30, "pension_voluntaria": 20, "renta_variable_global": 10},
    "moderado": {"cdt": 25, "fic_renta_fija": 25, "pension_voluntaria": 20,
                 "renta_variable_local": 10, "renta_variable_global": 20},
    "arriesgado": {"cdt": 10, "fic_renta_fija": 15, "pension_voluntaria": 15,
                   "renta_variable_local": 20, "renta_variable_global": 40},
}


@dataclass
class Paso:
    orden: int
    titulo: str
    detalle: str
    monto_mensual: int = 0


@dataclass
class PlanAhorro:
    ingreso_mensual: int
    gasto_mensual_promedio: int
    capacidad_ahorro_mensual: int
    regla_50_30_20: dict[str, int]
    fondo_emergencia_objetivo: int
    fondo_emergencia_actual: int
    perfil: str
    pasos: list[Paso]
    portafolio: list[dict]
    puede_invertir: bool
    mensaje: str
    aviso: str = AVISO_LEGAL


def plan_ahorro(ingreso_mensual: int, gasto_mensual_promedio: int, ahorro_liquido: int,
                perfil: str, diagnostico: Diagnostico, deudas_costosas_saldo: int = 0) -> PlanAhorro:
    perfil = perfil if perfil in PORTAFOLIOS else "conservador"
    capacidad = max(ingreso_mensual - gasto_mensual_promedio, 0)
    regla = {
        "necesidades_50": round(ingreso_mensual * 0.5),
        "deseos_30": round(ingreso_mensual * 0.3),
        "ahorro_y_deuda_20": round(ingreso_mensual * 0.2),
    }
    base_gasto = gasto_mensual_promedio or round(ingreso_mensual * 0.7)
    objetivo_fondo = base_gasto * MESES_FONDO_IDEAL
    minimo_fondo = base_gasto * MESES_FONDO_MINIMO
    pasos: list[Paso] = []
    restante = capacidad

    if capacidad == 0:
        pasos.append(Paso(1, "Crear margen de ahorro",
                          "Hoy tus gastos igualan o superan tus ingresos. Meta: liberar al menos el 10 % "
                          "del ingreso recortando las categorías no esenciales.", 0))
    # 1. Fondo de emergencia mínimo
    if ahorro_liquido < minimo_fondo and restante > 0:
        aporte = round(restante * (0.5 if diagnostico.nivel != "verde" else 0.6))
        pasos.append(Paso(len(pasos) + 1, "Fondo de emergencia (3 meses)",
                          f"Te faltan {minimo_fondo - ahorro_liquido:,.0f} COP. Guárdalo en una cuenta de alto "
                          "rendimiento o FIC a la vista.".replace(",", "."), aporte))
        restante -= aporte
    # 2. Deudas costosas
    if diagnostico.deudas_costosas and restante > 0:
        aporte = round(restante * (0.8 if diagnostico.nivel == "rojo" else 0.6))
        pasos.append(Paso(len(pasos) + 1, "Abonar a deudas costosas",
                          f"Abona extra a: {', '.join(diagnostico.deudas_costosas)} (tasas ≥ {TASA_ALTA_EA:.0%} "
                          "E.A.). Ningún producto de inversión conservador rinde más de lo que cuestan.", aporte))
        restante -= aporte
    # 3. Completar fondo a 6 meses
    if minimo_fondo <= ahorro_liquido < objetivo_fondo and restante > 0:
        aporte = round(restante * 0.4)
        pasos.append(Paso(len(pasos) + 1, "Completar fondo de emergencia (6 meses)",
                          "Llévalo de 3 a 6 meses de gastos.", aporte))
        restante -= aporte

    puede_invertir = diagnostico.nivel != "rojo" and restante > 0
    portafolio: list[dict] = []
    if puede_invertir:
        for clave, pct in PORTAFOLIOS[perfil].items():
            a = ACTIVOS[clave]
            portafolio.append({"clase": a.nombre, "porcentaje": pct, "monto_mensual": round(restante * pct / 100),
                               "riesgo": a.riesgo, "liquidez": a.liquidez, "descripcion": a.descripcion})
        pasos.append(Paso(len(pasos) + 1, f"Invertir de forma diversificada (perfil {perfil})",
                          "Reparte el saldo según el portafolio ilustrativo; revísalo cada 6 meses.", restante))
        msg = (f"Puedes ahorrar unos {capacidad:,.0f} COP al mes. Sigue los pasos en orden; "
               f"el portafolio {perfil} es una guía de diversificación.").replace(",", ".")
    elif diagnostico.nivel == "rojo":
        msg = "Primero sal de la zona roja de endeudamiento: no es momento de invertir, sino de pagar deudas."
    else:
        msg = "Concéntrate en crear margen de ahorro y tu fondo de emergencia antes de invertir."

    return PlanAhorro(
        ingreso_mensual=ingreso_mensual, gasto_mensual_promedio=gasto_mensual_promedio,
        capacidad_ahorro_mensual=capacidad, regla_50_30_20=regla,
        fondo_emergencia_objetivo=objetivo_fondo, fondo_emergencia_actual=ahorro_liquido,
        perfil=perfil, pasos=pasos, portafolio=portafolio, puede_invertir=puede_invertir, mensaje=msg,
    )


def progreso_meta(objetivo: int, ahorrado: int, fecha_limite: date | None, hoy: date | None = None) -> dict:
    """Porcentaje logrado y cuánto ahorrar por mes para llegar a tiempo."""
    hoy = hoy or date.today()
    faltante = max(objetivo - ahorrado, 0)
    pct = min(ahorrado / objetivo, 1.0) if objetivo else 0.0
    cuota = None
    meses = None
    if fecha_limite and faltante:
        meses = max((fecha_limite.year - hoy.year) * 12 + fecha_limite.month - hoy.month, 1)
        cuota = math.ceil(faltante / meses)
    return {"porcentaje": round(pct, 4), "faltante": faltante, "meses_restantes": meses,
            "ahorro_mensual_necesario": cuota}
