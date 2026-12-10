import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTH_MODO"] = "dev"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

ANA = {"X-Usuario-Dev": "ana"}
BETO = {"X-Usuario-Dev": "beto"}


@pytest.fixture(scope="module")
def c():
    return TestClient(app)


def test_flujo_copilot(c):
    r = c.put("/api/perfil", json={"ingreso_mensual": 5_000_000, "ahorro_liquido": 1_000_000}, headers=ANA)
    assert r.status_code == 200 and r.json()["ingreso_mensual"] == 5_000_000

    r = c.post("/api/movimientos/interpretar", json={"texto": "registra 45.000 en mercado"}, headers=ANA)
    assert r.status_code == 200
    assert r.json()["monto"] == 45_000 and "¿Lo registro?" in r.json()["mensaje"]

    r = c.post("/api/movimientos", json={"texto": "registra 45.000 en mercado"}, headers=ANA)
    assert r.status_code == 201
    assert r.json()["movimiento"]["categoria"] == "Alimentación"
    assert "$45.000" in r.json()["mensaje"]

    r = c.post("/api/movimientos", json={"monto": 30000, "categoria": "taxi"}, headers=ANA)
    assert r.json()["movimiento"]["categoria"] == "Transporte"

    r = c.post("/api/deudas", json={"nombre": "Tarjeta", "tipo": "tarjeta", "saldo": 8_000_000,
                                     "cuota_mensual": 2_200_000, "tasa_ea": 31}, headers=ANA)
    assert r.status_code == 201 and r.json()["tasa_ea"] == 0.31

    d = c.get("/api/endeudamiento", headers=ANA).json()
    assert d["nivel"] == "rojo" and d["razon_cuota_ingreso"] == 0.44

    a = c.get("/api/alertas", headers=ANA).json()
    assert a["nivel_general"] == "rojo" and a["alertas"]

    p = c.get("/api/plan-ahorro", headers=ANA).json()
    assert p["puede_invertir"] is False and p["aviso"]

    res = c.get("/api/resumen", headers=ANA).json()
    assert res["gastos"] == 75_000

    est = c.get("/api/estrategia-deudas?pago_extra_mensual=200000", headers=ANA).json()
    assert est["avalancha"]["pagable"]


def test_aislamiento_y_errores(c):
    movs = c.get("/api/movimientos", headers=ANA).json()
    assert movs
    assert c.get("/api/movimientos", headers=BETO).json() == []
    assert c.delete(f"/api/movimientos/{movs[0]['id']}", headers=BETO).status_code == 404
    assert c.post("/api/movimientos", json={"texto": "compré mercado"}, headers=ANA).status_code == 422
    assert c.get("/api/resumen?periodo=2026-13", headers=ANA).status_code == 422


def test_metas_y_presupuesto(c):
    r = c.post("/api/metas", json={"nombre": "Viaje", "objetivo": 2_000_000}, headers=BETO)
    meta_id = r.json()[0]["id"]
    r = c.post(f"/api/metas/{meta_id}/abonos", json={"monto": 500_000}, headers=BETO)
    assert r.json()[0]["porcentaje"] == 0.25
    r = c.put("/api/presupuestos", json={"categoria": "Transporte", "monto_mensual": 300_000}, headers=BETO)
    assert r.json() == {"Transporte": 300_000}


def test_openapi_y_config(c):
    esquema = c.get("/openapi.json").json()
    ops = {op["operationId"] for p in esquema["paths"].values() for op in p.values()}
    assert {"registrarMovimiento", "obtenerAlertas", "obtenerPlanAhorro"} <= ops
    assert c.get("/config.json").json()["modo"] == "dev"


def test_produccion_exige_token(c, monkeypatch):
    monkeypatch.setenv("AUTH_MODO", "entra")
    assert c.get("/api/perfil").status_code == 401
