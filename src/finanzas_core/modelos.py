"""Modelos de base de datos (SQLAlchemy 2.x).

Todos los montos se guardan en pesos colombianos enteros (COP). Cada tabla
lleva ``usuario_id`` para aislar los datos de cada persona (el ``oid`` de
Microsoft Entra ID en producción).
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

TIPOS_MOVIMIENTO = ("gasto", "ingreso")
TIPOS_DEUDA = ("tarjeta", "consumo", "libranza", "vehiculo", "hipotecario", "educativo", "informal", "otro")
PERFILES_RIESGO = ("conservador", "moderado", "arriesgado")


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), default="")
    ingreso_mensual: Mapped[int] = mapped_column(BigInteger, default=0)
    ahorro_liquido: Mapped[int] = mapped_column(BigInteger, default=0)
    perfil_riesgo: Mapped[str] = mapped_column(String(20), default="conservador")
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Cuenta(Base):
    """Credenciales para el inicio de sesión propio (AUTH_MODO=local)."""
    __tablename__ = "cuentas"

    usuario: Mapped[str] = mapped_column(String(64), primary_key=True)  # en minúsculas
    clave_hash: Mapped[str] = mapped_column(String(256))
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Movimiento(Base):
    __tablename__ = "movimientos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    tipo: Mapped[str] = mapped_column(String(10), default="gasto")
    monto: Mapped[int] = mapped_column(BigInteger)
    categoria: Mapped[str] = mapped_column(String(40), default="Otros")
    descripcion: Mapped[str] = mapped_column(String(250), default="")
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Deuda(Base):
    __tablename__ = "deudas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(20), default="consumo")
    saldo: Mapped[int] = mapped_column(BigInteger)
    tasa_ea: Mapped[float] = mapped_column(Float, default=0.0)  # tasa efectiva anual, 0.28 = 28 % E.A.
    cuota_mensual: Mapped[int] = mapped_column(BigInteger, default=0)


class Presupuesto(Base):
    __tablename__ = "presupuestos"
    __table_args__ = (UniqueConstraint("usuario_id", "categoria"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), index=True)
    categoria: Mapped[str] = mapped_column(String(40))
    monto_mensual: Mapped[int] = mapped_column(BigInteger)


class Meta(Base):
    __tablename__ = "metas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    objetivo: Mapped[int] = mapped_column(BigInteger)
    ahorrado: Mapped[int] = mapped_column(BigInteger, default=0)
    fecha_limite: Mapped[date | None] = mapped_column(Date, nullable=True)
