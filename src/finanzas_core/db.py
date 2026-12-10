"""Conexión a la base de datos: SQLite en local/pruebas, PostgreSQL en la nube."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .modelos import Base


def url_por_defecto() -> str:
    """SQLite fuera de OneDrive (evita conflictos de sincronización)."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "FinanzasGPA"
    base.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(base / 'finanzas.db').as_posix()}"


def crear_motor(url: str | None = None) -> Engine:
    url = url or os.environ.get("DATABASE_URL") or url_por_defecto()
    if url.startswith("postgres://"):  # formato heredado de algunos proveedores
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True
    motor = create_engine(url, **kwargs)
    Base.metadata.create_all(motor)
    return motor


def fabrica_sesiones(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, expire_on_commit=False)
