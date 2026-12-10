"""Fachada de alto nivel: lo que usan la API, Copilot y cualquier script.

Ejemplo de uso como librería::

    from finanzas_core import abrir
    with abrir("sqlite:///mis_finanzas.db", "yo@correo.com") as f:
        f.registrar_texto("45 mil en mercado")
        print(f.alertas())
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from typing import Iterator

from . import alertas as motor_alertas
from .ahorro import PlanAhorro, plan_ahorro, progreso_meta
from .categorias import categoria_valida
from .db import crear_motor, fabrica_sesiones
from .endeudamiento import Diagnostico, comparar_estrategias, diagnosticar
from .gastos import Resumen, meses_anteriores, periodo_de, rango_mes, resumir
from .modelos import PERFILES_RIESGO, TIPOS_DEUDA, TIPOS_MOVIMIENTO, Movimiento
from .parser_texto import interpretar
from .repositorio import Repositorio


class FinanzasGPA:
    def __init__(self, repo: Repositorio, hoy: date | None = None):
        self.repo = repo
        self._hoy = hoy

    @property
    def hoy(self) -> date:
        return self._hoy or date.today()

    # ------------------------------------------------------------- registrar
    def interpretar(self, texto: str):
        return interpretar(texto, self.hoy)

    def registrar(self, monto: int, tipo: str = "gasto", categoria: str | None = None,
                  fecha: date | None = None, descripcion: str = "") -> Movimiento:
        if tipo not in TIPOS_MOVIMIENTO:
            raise ValueError(f"tipo debe ser uno de {TIPOS_MOVIMIENTO}")
        if monto <= 0:
            raise ValueError("El monto debe ser mayor que cero")
        cat = categoria_valida(categoria or descripcion or "", tipo)
        return self.repo.agregar_movimiento(monto=int(monto), tipo=tipo, categoria=cat,
                                            fecha=fecha or self.hoy, descripcion=descripcion[:250])

    def registrar_texto(self, texto: str, **forzar) -> tuple[Movimiento, list[str]]:
        """Interpreta la frase y la guarda. ``forzar`` permite corregir monto/categoría/fecha/tipo."""
        i = self.interpretar(texto)
        mov = self.registrar(
            monto=forzar.get("monto") or i.monto,
            tipo=forzar.get("tipo") or i.tipo,
            categoria=forzar.get("categoria") or i.categoria,
            fecha=forzar.get("fecha") or i.fecha,
            descripcion=forzar.get("descripcion") or i.descripcion,
        )
        return mov, i.advertencias

    # ---------------------------------------------------------------- análisis
    def resumen(self, periodo: str | None = None) -> Resumen:
        periodo = periodo or periodo_de(self.hoy)
        inicio, fin = rango_mes(periodo)
        return resumir(self.repo.movimientos(inicio, fin), periodo, self.repo.presupuestos())

    def _historial(self, n: int = 3) -> list[Resumen]:
        periodos = meses_anteriores(periodo_de(self.hoy), n)
        inicio, _ = rango_mes(periodos[0])
        fin, _ = rango_mes(periodo_de(self.hoy))
        movs = self.repo.movimientos(inicio, fin)
        return [r for r in (resumir(movs, p) for p in periodos) if r.ingresos or r.gastos]

    def gasto_mensual_promedio(self) -> int:
        hist = self._historial()
        if hist:
            return round(sum(r.gastos for r in hist) / len(hist))
        return self.resumen().gastos

    def ingreso_mensual(self) -> int:
        u = self.repo.usuario()
        if u.ingreso_mensual:
            return u.ingreso_mensual
        hist = self._historial()
        if hist:
            return round(sum(r.ingresos for r in hist) / len(hist))
        return self.resumen().ingresos

    def diagnostico(self) -> Diagnostico:
        u = self.repo.usuario()
        balances = [r.balance for r in self._historial(2)]
        return diagnosticar(self.ingreso_mensual(), self.repo.deudas(), self.gasto_mensual_promedio(),
                            u.ahorro_liquido, balances)

    def estrategia_deudas(self, pago_extra_mensual: int = 0) -> dict:
        return comparar_estrategias(self.repo.deudas(), pago_extra_mensual)

    def alertas(self, periodo: str | None = None):
        return motor_alertas.generar(self.resumen(periodo), self.diagnostico())

    def plan_ahorro(self) -> PlanAhorro:
        u = self.repo.usuario()
        return plan_ahorro(self.ingreso_mensual(), self.gasto_mensual_promedio(), u.ahorro_liquido,
                           u.perfil_riesgo, self.diagnostico())

    # ------------------------------------------------------------ configuración
    def perfil(self, **campos):
        if campos.get("perfil_riesgo") and campos["perfil_riesgo"] not in PERFILES_RIESGO:
            raise ValueError(f"perfil_riesgo debe ser uno de {PERFILES_RIESGO}")
        return self.repo.actualizar_perfil(**campos) if campos else self.repo.usuario()

    def agregar_deuda(self, nombre: str, saldo: int, cuota_mensual: int, tasa_ea: float = 0.0,
                      tipo: str = "consumo"):
        if tipo not in TIPOS_DEUDA:
            raise ValueError(f"tipo debe ser uno de {TIPOS_DEUDA}")
        if tasa_ea > 1.5:  # el usuario escribió 28 en vez de 0.28
            tasa_ea = tasa_ea / 100
        return self.repo.agregar_deuda(nombre=nombre, saldo=int(saldo), cuota_mensual=int(cuota_mensual),
                                       tasa_ea=float(tasa_ea), tipo=tipo)

    def fijar_presupuesto(self, categoria: str, monto_mensual: int):
        return self.repo.fijar_presupuesto(categoria_valida(categoria), int(monto_mensual))

    def agregar_meta(self, nombre: str, objetivo: int, fecha_limite: date | None = None, ahorrado: int = 0):
        return self.repo.agregar_meta(nombre=nombre, objetivo=int(objetivo), fecha_limite=fecha_limite,
                                      ahorrado=int(ahorrado))

    def metas(self) -> list[dict]:
        return [{"id": m.id, "nombre": m.nombre, "objetivo": m.objetivo, "ahorrado": m.ahorrado,
                 "fecha_limite": m.fecha_limite,
                 **progreso_meta(m.objetivo, m.ahorrado, m.fecha_limite, self.hoy)} for m in self.repo.metas()]


@contextmanager
def abrir(url_bd: str | None, usuario_id: str, nombre: str = "") -> Iterator[FinanzasGPA]:
    """Abre la librería contra una base de datos para un usuario (uso fuera de la API)."""
    motor = crear_motor(url_bd)
    with fabrica_sesiones(motor)() as sesion:
        repo = Repositorio(sesion, usuario_id)
        repo.usuario(nombre)
        yield FinanzasGPA(repo)
    motor.dispose()
