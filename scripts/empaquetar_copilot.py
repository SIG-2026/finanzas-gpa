"""Arma el paquete .zip del agente declarativo de Microsoft 365 Copilot.

1. Exporta el OpenAPI de la API (convertido a 3.0.3, que es lo que acepta Copilot)
   con seguridad OAuth 2.0 de Microsoft Entra ID.
2. Rellena las plantillas de copilot/plantillas con los valores del .env.
3. Valida que todas las funciones del plugin existan en el OpenAPI.
4. Genera copilot/build/finanzas-gpa-copilot.zip para cargarlo en Teams / Microsoft 365.

Uso:  python scripts/empaquetar_copilot.py
"""
import copy
import json
import os
import sys
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import yaml
from dotenv import load_dotenv, set_key

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "src")]
PLANTILLAS = RAIZ / "copilot" / "plantillas"
SALIDA = RAIZ / "copilot" / "build"
ENV = RAIZ / ".env"


def a_openapi_30(nodo):
    """Convierte construcciones de OpenAPI 3.1 (FastAPI) a 3.0.3."""
    if isinstance(nodo, list):
        return [a_openapi_30(x) for x in nodo]
    if not isinstance(nodo, dict):
        return nodo
    nodo = {k: a_openapi_30(v) for k, v in nodo.items()}
    for clave in ("anyOf", "oneOf"):
        opciones = nodo.get(clave)
        if isinstance(opciones, list) and any(o == {"type": "null"} for o in opciones):
            resto = [o for o in opciones if o != {"type": "null"}]
            del nodo[clave]
            if len(resto) == 1:
                nodo = {**resto[0], **nodo}
            else:
                nodo[clave] = resto
            nodo["nullable"] = True
    for exc, lim in (("exclusiveMinimum", "minimum"), ("exclusiveMaximum", "maximum")):
        if isinstance(nodo.get(exc), (int, float)) and not isinstance(nodo.get(exc), bool):
            nodo[lim] = nodo[exc]
            nodo[exc] = True
    if "const" in nodo:
        nodo["enum"] = [nodo.pop("const")]
    if "examples" in nodo and isinstance(nodo["examples"], list):
        ej = nodo.pop("examples")
        if ej:
            nodo["example"] = ej[0]
    if "$ref" in nodo and len(nodo) > 1:  # 3.0 no admite hermanos de $ref
        nodo = {"allOf": [{"$ref": nodo.pop("$ref")}], **nodo}
    return nodo


def exportar_openapi(api_url: str, tenant: str, client_id: str) -> dict:
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    from api.main import app

    esquema = copy.deepcopy(app.openapi())
    esquema = a_openapi_30(esquema)
    esquema["openapi"] = "3.0.3"
    esquema["servers"] = [{"url": api_url}]
    esquema["paths"] = {p: v for p, v in esquema["paths"].items() if p.startswith("/api/")}
    for operaciones in esquema["paths"].values():
        for op in operaciones.values():
            op.setdefault("description", op.get("summary", ""))
    esquema.setdefault("components", {})["securitySchemes"] = {
        "entra": {
            "type": "oauth2",
            "flows": {"authorizationCode": {
                "authorizationUrl": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
                "tokenUrl": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
                "refreshUrl": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
                "scopes": {f"api://{client_id}/access_as_user": "Acceder a mis finanzas"},
            }},
        }
    }
    esquema["security"] = [{"entra": [f"api://{client_id}/access_as_user"]}]
    return esquema


def main() -> None:
    load_dotenv(ENV)
    api_url = os.environ.get("COPILOT_API_URL", "").rstrip("/")
    tenant = os.environ.get("ENTRA_TENANT_ID", "")
    client_id = os.environ.get("ENTRA_CLIENT_ID", "")
    faltan = [n for n, v in {"COPILOT_API_URL": api_url, "ENTRA_TENANT_ID": tenant,
                             "ENTRA_CLIENT_ID": client_id}.items() if not v]
    if faltan:
        print("Aviso: faltan en .env -> " + ", ".join(faltan) + ". Se usarán valores de ejemplo.")
    api_url = api_url or "https://finanzas-gpa.azurewebsites.net"
    tenant = tenant or "00000000-0000-0000-0000-000000000000"
    client_id = client_id or "00000000-0000-0000-0000-000000000000"

    app_id = os.environ.get("COPILOT_APP_ID")
    if not app_id:
        app_id = str(uuid.uuid4())
        if ENV.exists():
            set_key(str(ENV), "COPILOT_APP_ID", app_id)  # el id debe ser estable entre versiones
    valores = {
        "{{API_URL}}": api_url,
        "{{APP_ID}}": app_id,
        "{{OAUTH_REFERENCE_ID}}": os.environ.get("COPILOT_OAUTH_REFERENCE_ID") or "PENDIENTE_REGISTRO_OAUTH",
        "{{DESARROLLADOR}}": os.environ.get("COPILOT_DESARROLLADOR") or "Finanzas GPA",
        "{{DOMINIO}}": urlparse(api_url).hostname or "localhost",
    }

    def rellenar(texto: str) -> str:
        for k, v in valores.items():
            texto = texto.replace(k, v)
        return texto

    SALIDA.mkdir(parents=True, exist_ok=True)
    openapi = exportar_openapi(api_url, tenant, client_id)
    (SALIDA / "openapi.yaml").write_text(yaml.safe_dump(openapi, allow_unicode=True, sort_keys=False), "utf-8")

    agente = json.loads((PLANTILLAS / "declarativeAgent.json").read_text("utf-8"))
    agente["instructions"] = (PLANTILLAS / "instrucciones.md").read_text("utf-8").strip()
    if len(agente["instructions"]) > 8000:
        sys.exit("Las instrucciones superan 8000 caracteres.")
    (SALIDA / "declarativeAgent.json").write_text(json.dumps(agente, ensure_ascii=False, indent=2), "utf-8")

    plugin_txt = rellenar((PLANTILLAS / "ai-plugin.json").read_text("utf-8"))
    plugin = json.loads(plugin_txt)
    ops = {op["operationId"] for p in openapi["paths"].values() for op in p.values()}
    funciones = {f["name"] for f in plugin["functions"]}
    huerfanas = (funciones | set(plugin["runtimes"][0]["run_for_functions"])) - ops
    if huerfanas:
        sys.exit(f"Funciones del plugin sin operación en el OpenAPI: {sorted(huerfanas)}")
    (SALIDA / "ai-plugin.json").write_text(plugin_txt, "utf-8")

    (SALIDA / "manifest.json").write_text(rellenar((PLANTILLAS / "manifest.json").read_text("utf-8")), "utf-8")
    for icono in ("color.png", "outline.png"):
        (SALIDA / icono).write_bytes((PLANTILLAS / icono).read_bytes())

    zip_ruta = SALIDA / "finanzas-gpa-copilot.zip"
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in ("manifest.json", "declarativeAgent.json", "ai-plugin.json", "openapi.yaml",
                       "color.png", "outline.png"):
            z.write(SALIDA / nombre, nombre)
    print(f"Paquete listo: {zip_ruta}  ({len(funciones)} funciones, API {api_url})")
    if valores["{{OAUTH_REFERENCE_ID}}"] == "PENDIENTE_REGISTRO_OAUTH":
        print("Falta COPILOT_OAUTH_REFERENCE_ID: regístralo en el Portal para desarrolladores de Teams "
              "(Herramientas > Registro de clientes OAuth) y vuelve a empaquetar.")


if __name__ == "__main__":
    main()
