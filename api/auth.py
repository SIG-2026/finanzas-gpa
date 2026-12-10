"""Autenticación: Microsoft Entra ID, usuario/contraseña propios o modo de desarrollo.

Variables de entorno:
    AUTH_MODO           entra (Microsoft 365) | local (usuario y contraseña propios) |
                        dev (solo este PC: usuario por cabecera X-Usuario-Dev, sin contraseña)
    SECRET_KEY          (modo local) clave larga y aleatoria para firmar las sesiones
    REGISTRO_CODIGO     (modo local, opcional) código de invitación que exige el registro
    ENTRA_TENANT_ID     id del inquilino (tenant) de Microsoft 365
    ENTRA_CLIENT_ID     id de la aplicación registrada para la API
    ENTRA_AUDIENCIAS    audiencias aceptadas separadas por coma (por defecto api://<client_id>,<client_id>)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException, status


@dataclass
class UsuarioActual:
    id: str
    nombre: str


def modo() -> str:
    return os.environ.get("AUTH_MODO", "entra").lower()


@lru_cache
def _cliente_jwks(tenant: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys", cache_keys=True)


def _validar_token(token: str) -> UsuarioActual:
    tenant = os.environ.get("ENTRA_TENANT_ID", "")
    client_id = os.environ.get("ENTRA_CLIENT_ID", "")
    if not tenant or not client_id:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Autenticación no configurada")
    audiencias = [a.strip() for a in os.environ.get("ENTRA_AUDIENCIAS", "").split(",") if a.strip()] \
        or [f"api://{client_id}", client_id]
    emisores = [f"https://login.microsoftonline.com/{tenant}/v2.0", f"https://sts.windows.net/{tenant}/"]
    try:
        clave = _cliente_jwks(tenant).get_signing_key_from_jwt(token).key
        datos = jwt.decode(token, clave, algorithms=["RS256"], audience=audiencias, issuer=emisores,
                           options={"require": ["exp", "iss", "aud"]})
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Token inválido: {e}") from e
    oid = datos.get("oid") or datos.get("sub")
    if not oid:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "El token no identifica al usuario")
    return UsuarioActual(id=oid, nombre=datos.get("name") or datos.get("preferred_username") or "")


# ------------------------------------------------------------ modo local
DURACION_SESION = 30 * 24 * 3600  # 30 días
_ITER_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def _secreto() -> str:
    clave = os.environ.get("SECRET_KEY", "")
    if len(clave) < 32:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            "SECRET_KEY no configurada (mínimo 32 caracteres)")
    return clave


def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, dklen=32, **_ITER_SCRYPT)
    return "scrypt$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def verificar_clave(clave: str, guardado: str) -> bool:
    try:
        _, sal_b64, h_b64 = guardado.split("$")
        h = hashlib.scrypt(clave.encode(), salt=base64.b64decode(sal_b64), dklen=32, **_ITER_SCRYPT)
        return hmac.compare_digest(h, base64.b64decode(h_b64))
    except (ValueError, TypeError):
        return False


def emitir_token(usuario: str) -> str:
    ahora = int(time.time())
    return jwt.encode({"sub": usuario, "iat": ahora, "exp": ahora + DURACION_SESION, "iss": "finanzas-gpa"},
                      _secreto(), algorithm="HS256")


def _validar_token_local(token: str) -> UsuarioActual:
    try:
        datos = jwt.decode(token, _secreto(), algorithms=["HS256"], issuer="finanzas-gpa",
                           options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión vencida o inválida; vuelve a ingresar") from e
    return UsuarioActual(id=f"local:{datos['sub']}", nombre=datos["sub"])


class LimiteIntentos:
    """Bloquea 5 minutos un usuario tras 5 intentos fallidos (protección básica)."""

    def __init__(self, maximo: int = 5, bloqueo: int = 300):
        self.maximo, self.bloqueo = maximo, bloqueo
        self._fallos: dict[str, list[float]] = {}

    def bloqueado(self, clave: str) -> bool:
        ahora = time.time()
        fallos = [t for t in self._fallos.get(clave, []) if ahora - t < self.bloqueo]
        self._fallos[clave] = fallos
        return len(fallos) >= self.maximo

    def fallo(self, clave: str) -> None:
        self._fallos.setdefault(clave, []).append(time.time())

    def limpiar(self, clave: str) -> None:
        self._fallos.pop(clave, None)


# ------------------------------------------------------------ dependencia
def usuario_actual(authorization: str | None = Header(default=None),
                   x_usuario_dev: str | None = Header(default=None)) -> UsuarioActual:
    m = modo()
    if m == "dev":
        uid = (x_usuario_dev or "dev").strip()[:64]
        return UsuarioActual(id=f"dev:{uid}", nombre=uid)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta el token de acceso",
                            headers={"WWW-Authenticate": "Bearer"})
    token = authorization.split(" ", 1)[1]
    return _validar_token_local(token) if m == "local" else _validar_token(token)
