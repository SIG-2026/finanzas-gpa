import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402


@pytest.fixture
def c(monkeypatch):
    monkeypatch.setenv("AUTH_MODO", "local")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("REGISTRO_CODIGO", "familia2026")
    return TestClient(app)


def test_registro_ingreso_y_aislamiento(c):
    assert c.get("/config.json").json()["registroConCodigo"] is True
    assert c.post("/auth/registro", json={"usuario": "maria", "clave": "secreta123"}).status_code == 403
    r = c.post("/auth/registro", json={"usuario": "Maria", "clave": "secreta123", "codigo": "familia2026"})
    assert r.status_code == 201
    tok_m = r.json()["token"]
    assert c.post("/auth/registro", json={"usuario": "maria", "clave": "otra12345", "codigo": "familia2026"}).status_code == 409
    assert c.post("/auth/registro", json={"usuario": "pepe", "clave": "corta", "codigo": "familia2026"}).status_code == 422

    assert c.post("/auth/ingreso", json={"usuario": "maria", "clave": "mala"}).status_code == 401
    r = c.post("/auth/ingreso", json={"usuario": "MARIA", "clave": "secreta123"})
    assert r.status_code == 200

    hm = {"Authorization": f"Bearer {tok_m}"}
    assert c.post("/api/movimientos", json={"texto": "45 mil mercado"}, headers=hm).status_code == 201
    tok_j = c.post("/auth/registro", json={"usuario": "juan", "clave": "secreta123", "codigo": "familia2026"}).json()["token"]
    assert c.get("/api/movimientos", headers={"Authorization": f"Bearer {tok_j}"}).json() == []
    assert len(c.get("/api/movimientos", headers=hm).json()) == 1


def test_sin_token_o_token_falso(c):
    assert c.get("/api/perfil").status_code == 401
    assert c.get("/api/perfil", headers={"Authorization": "Bearer abc"}).status_code == 401
    # Las cabeceras de modo dev no sirven en modo local
    assert c.get("/api/perfil", headers={"X-Usuario-Dev": "maria"}).status_code == 401


def test_bloqueo_por_intentos(c):
    c.post("/auth/registro", json={"usuario": "lucia", "clave": "secreta123", "codigo": "familia2026"})
    for _ in range(5):
        c.post("/auth/ingreso", json={"usuario": "lucia", "clave": "mal"})
    assert c.post("/auth/ingreso", json={"usuario": "lucia", "clave": "secreta123"}).status_code == 429
