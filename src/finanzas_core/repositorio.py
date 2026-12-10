"""Acceso a datos. Cada consulta se filtra SIEMPRE por el usuario del repositorio."""
from __future__ import annotations

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .modelos import Deuda, Meta, Movimiento, Presupuesto, Usuario


class NoEncontrado(LookupError):
    pass


class Repositorio:
    def __init__(self, sesion: Session, usuario_id: str):
        if not usuario_id:
            raise ValueError("usuario_id requerido")
        self.s = sesion
        self.usuario_id = usuario_id

    # ----------------------------------------------------------------- usuario
    def usuario(self, nombre: str = "") -> Usuario:
        u = self.s.get(Usuario, self.usuario_id)
        if u is None:
            u = Usuario(id=self.usuario_id, nombre=nombre)
            self.s.add(u)
            try:
                self.s.commit()
            except IntegrityError:  # otra petición simultánea lo creó primero
                self.s.rollback()
                u = self.s.get(Usuario, self.usuario_id)
        elif nombre and not u.nombre:
            u.nombre = nombre
            self.s.commit()
        return u

    def actualizar_perfil(self, **campos) -> Usuario:
        u = self.usuario()
        for k in ("nombre", "ingreso_mensual", "ahorro_liquido", "perfil_riesgo"):
            if campos.get(k) is not None:
                setattr(u, k, campos[k])
        self.s.commit()
        return u

    # ------------------------------------------------------------- movimientos
    def agregar_movimiento(self, **datos) -> Movimiento:
        self.usuario()
        m = Movimiento(usuario_id=self.usuario_id, **datos)
        self.s.add(m)
        self.s.commit()
        return m

    def movimientos(self, desde: date | None = None, hasta: date | None = None,
                    limite: int | None = None) -> list[Movimiento]:
        q = select(Movimiento).where(Movimiento.usuario_id == self.usuario_id)
        if desde:
            q = q.where(Movimiento.fecha >= desde)
        if hasta:
            q = q.where(Movimiento.fecha < hasta)
        q = q.order_by(Movimiento.fecha.desc(), Movimiento.id.desc())
        if limite:
            q = q.limit(limite)
        return list(self.s.scalars(q))

    def eliminar_movimiento(self, movimiento_id: int) -> None:
        self._borrar(Movimiento, movimiento_id)

    # ------------------------------------------------------------------ deudas
    def agregar_deuda(self, **datos) -> Deuda:
        self.usuario()
        d = Deuda(usuario_id=self.usuario_id, **datos)
        self.s.add(d)
        self.s.commit()
        return d

    def deudas(self) -> list[Deuda]:
        return list(self.s.scalars(select(Deuda).where(Deuda.usuario_id == self.usuario_id).order_by(Deuda.id)))

    def actualizar_deuda(self, deuda_id: int, **campos) -> Deuda:
        d = self._propio(Deuda, deuda_id)
        for k, v in campos.items():
            if v is not None:
                setattr(d, k, v)
        self.s.commit()
        return d

    def eliminar_deuda(self, deuda_id: int) -> None:
        self._borrar(Deuda, deuda_id)

    # ------------------------------------------------------------- presupuesto
    def fijar_presupuesto(self, categoria: str, monto_mensual: int) -> Presupuesto:
        self.usuario()
        p = self.s.scalar(select(Presupuesto).where(Presupuesto.usuario_id == self.usuario_id,
                                                    Presupuesto.categoria == categoria))
        if monto_mensual <= 0:
            if p:
                self.s.delete(p)
                self.s.commit()
            return Presupuesto(usuario_id=self.usuario_id, categoria=categoria, monto_mensual=0)
        if p is None:
            p = Presupuesto(usuario_id=self.usuario_id, categoria=categoria, monto_mensual=monto_mensual)
            self.s.add(p)
        else:
            p.monto_mensual = monto_mensual
        self.s.commit()
        return p

    def presupuestos(self) -> dict[str, int]:
        filas = self.s.scalars(select(Presupuesto).where(Presupuesto.usuario_id == self.usuario_id))
        return {p.categoria: p.monto_mensual for p in filas}

    # ------------------------------------------------------------------- metas
    def agregar_meta(self, **datos) -> Meta:
        self.usuario()
        m = Meta(usuario_id=self.usuario_id, **datos)
        self.s.add(m)
        self.s.commit()
        return m

    def metas(self) -> list[Meta]:
        return list(self.s.scalars(select(Meta).where(Meta.usuario_id == self.usuario_id).order_by(Meta.id)))

    def abonar_meta(self, meta_id: int, monto: int) -> Meta:
        m = self._propio(Meta, meta_id)
        m.ahorrado = max(m.ahorrado + monto, 0)
        self.s.commit()
        return m

    def eliminar_meta(self, meta_id: int) -> None:
        self._borrar(Meta, meta_id)

    # ---------------------------------------------------------------- internos
    def _propio(self, modelo, id_: int):
        obj = self.s.scalar(select(modelo).where(modelo.id == id_, modelo.usuario_id == self.usuario_id))
        if obj is None:
            raise NoEncontrado(f"{modelo.__name__} {id_} no existe")
        return obj

    def _borrar(self, modelo, id_: int) -> None:
        r = self.s.execute(delete(modelo).where(modelo.id == id_, modelo.usuario_id == self.usuario_id))
        if r.rowcount == 0:
            raise NoEncontrado(f"{modelo.__name__} {id_} no existe")
        self.s.commit()
