from datetime import date
from types import SimpleNamespace as D

import pytest

from finanzas_core import (
    ErrorInterpretacion, FinanzasGPA, Repositorio, comparar_estrategias, crear_motor, diagnosticar,
    fabrica_sesiones, interpretar, simular_pago,
)
from finanzas_core.parser_texto import convertir_numero

HOY = date(2026, 12, 10)


# ------------------------------------------------------------------ parser
@pytest.mark.parametrize("texto,monto,tipo,categoria", [
    ("registra 45.000 en mercado", 45_000, "gasto", "Alimentación"),
    ("45 mil mercado", 45_000, "gasto", "Alimentación"),
    ("20 lucas almuerzo", 20_000, "gasto", "Alimentación"),
    ("50k taxi", 50_000, "gasto", "Transporte"),
    ("1,2 millones arriendo", 1_200_000, "gasto", "Vivienda"),
    ("pagué $ 180.500 de la luz", 180_500, "gasto", "Servicios públicos"),
    ("me pagaron el salario 3.500.000", 3_500_000, "ingreso", "Salario"),
    ("netflix 44.900", 44_900, "gasto", "Entretenimiento"),
])
def test_interpretar(texto, monto, tipo, categoria):
    r = interpretar(texto, HOY)
    assert (r.monto, r.tipo, r.categoria) == (monto, tipo, categoria)


def test_interpretar_fechas():
    assert interpretar("30 mil taxi ayer", HOY).fecha == date(2026, 12, 9)
    r = interpretar("1.200.000 arriendo el 5 de diciembre", HOY)
    assert (r.monto, r.fecha) == (1_200_000, date(2026, 12, 5))
    assert interpretar("gasolina 120.000 28/11", HOY).fecha == date(2026, 11, 28)
    # Fecha "futura" sin año => año anterior
    assert interpretar("35 mil cine 20 de diciembre", HOY).fecha == date(2025, 12, 20)


def test_interpretar_sin_monto():
    with pytest.raises(ErrorInterpretacion):
        interpretar("compré mercado", HOY)


def test_convertir_numero():
    assert convertir_numero("1.500.000,50") == 1_500_000.5
    assert convertir_numero("1,5", "millones") == 1.5
    assert convertir_numero("45.000") == 45_000


# ---------------------------------------------------------- endeudamiento
def deuda(nombre, saldo, cuota, tasa, tipo="consumo"):
    return D(nombre=nombre, saldo=saldo, cuota_mensual=cuota, tasa_ea=tasa, tipo=tipo)


def test_semaforo_cuota_ingreso():
    ingreso = 5_000_000
    verde = diagnosticar(ingreso, [deuda("a", 5_000_000, 1_000_000, 0.15, "vehiculo")])
    amarillo = diagnosticar(ingreso, [deuda("a", 10_000_000, 1_900_000, 0.15, "libranza")])  # 38 %
    rojo = diagnosticar(ingreso, [deuda("a", 20_000_000, 2_500_000, 0.15, "libranza")])  # 50 %
    assert verde.nivel == "verde"
    assert amarillo.nivel == "amarillo" and amarillo.razon_cuota_ingreso == 0.38
    assert rojo.nivel == "rojo"


def test_alertas_tasa_alta_informal_y_deficit():
    d = diagnosticar(4_000_000, [deuda("Tarjeta X", 3_000_000, 300_000, 0.30, "tarjeta"),
                                 deuda("Prestamista", 500_000, 100_000, 2.0, "informal")],
                     gasto_mensual_promedio=3_000_000, ahorro_liquido=0, balances_recientes=[-1, -1])
    codigos = {a.codigo for a in d.alertas}
    assert d.nivel == "rojo"
    assert {"tasa_alta", "informal", "deficit", "fondo_emergencia", "deuda_consumo"} <= codigos


def test_avalancha_ahorra_intereses():
    deudas = [deuda("Tarjeta", 4_000_000, 200_000, 0.32, "tarjeta"),
              deuda("Libre inversión", 2_000_000, 150_000, 0.18),
              deuda("Celular", 600_000, 60_000, 0.25)]
    r = comparar_estrategias(deudas, 300_000)
    assert r["avalancha"].pagable and r["bola_de_nieve"].pagable
    assert r["avalancha"].intereses_totales <= r["bola_de_nieve"].intereses_totales
    assert r["bola_de_nieve"].orden_pago[0] == "Celular"


def test_deuda_impagable():
    r = simular_pago([deuda("x", 10_000_000, 50_000, 0.30)], 0)
    assert not r.pagable and r.meses is None


# ------------------------------------------------------- servicio + aislamiento
@pytest.fixture
def sesion():
    motor = crear_motor("sqlite://")
    with fabrica_sesiones(motor)() as s:
        yield s


def test_flujo_completo_y_aislamiento(sesion):
    ana = FinanzasGPA(Repositorio(sesion, "ana"), hoy=HOY)
    ana.perfil(ingreso_mensual=4_000_000, ahorro_liquido=500_000, perfil_riesgo="moderado")
    ana.registrar_texto("me pagaron el salario 4.000.000 el 1 de diciembre")
    mov, _ = ana.registrar_texto("registra 45.000 en mercado")
    assert mov.categoria == "Alimentación" and mov.fecha == HOY
    ana.fijar_presupuesto("mercado", 40_000)  # se normaliza a Alimentación
    ana.agregar_deuda("Tarjeta", 3_000_000, 1_500_000, 28, "tarjeta")  # 28 => 0.28

    res = ana.resumen()
    assert res.ingresos == 4_000_000 and res.gastos == 45_000
    codigos = {a.codigo for a in ana.alertas()}
    assert "presupuesto_excedido" in codigos and "tasa_alta" in codigos
    assert ana.diagnostico().nivel == "amarillo"  # 37,5 %

    plan = ana.plan_ahorro()
    assert plan.aviso and plan.pasos

    beto = FinanzasGPA(Repositorio(sesion, "beto"), hoy=HOY)
    assert beto.resumen().gastos == 0
    assert beto.repo.deudas() == []
    with pytest.raises(LookupError):
        beto.repo.eliminar_movimiento(mov.id)  # no puede borrar datos de Ana


def test_metas(sesion):
    f = FinanzasGPA(Repositorio(sesion, "u"), hoy=HOY)
    m = f.agregar_meta("Viaje", 3_000_000, date(2027, 6, 30), 600_000)
    info = f.metas()[0]
    assert info["porcentaje"] == 0.2 and info["meses_restantes"] == 6
    assert info["ahorro_mensual_necesario"] == 400_000
    f.repo.abonar_meta(m.id, 400_000)
    assert f.metas()[0]["ahorrado"] == 1_000_000


def test_plan_en_rojo_no_invierte():
    from finanzas_core import plan_ahorro
    diag = diagnosticar(3_000_000, [deuda("a", 9_000_000, 1_500_000, 0.3, "tarjeta")])
    p = plan_ahorro(3_000_000, 2_000_000, 0, "arriesgado", diag)
    assert not p.puede_invertir and p.portafolio == []
