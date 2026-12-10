"""Autenticación con Microsoft Entra ID (tokens Bearer de Copilot y de la PWA).

Variables de entorno:
    AUTH_MODO           entra (producción) | dev (solo local: usuario por cabecera X-Usuario-Dev)
    ENTRA_TENANT_ID     id del inquilino (tenant) de Microsoft 365
    ENTRA_CLIENT_ID     id de la aplicación registrada para la API
    ENTRA_AUDIENCIAS    audiencias aceptadas separadas por coma (por defecto api://<client_id>,<client_id>)
"""
from __future__ import annotations

import os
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


def usuario_actual(authorization: str | None = Header(default=None),
                   x_usuario_dev: str | None = Header(default=None)) -> UsuarioActual:
    if modo() == "dev":
        uid = (x_usuario_dev or "dev").strip()[:64]
        return UsuarioActual(id=f"dev:{uid}", nombre=uid)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta el token de acceso",
                            headers={"WWW-Authenticate": "Bearer"})
    return _validar_token(authorization.split(" ", 1)[1])
