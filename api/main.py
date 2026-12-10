"""API REST de Finanzas GPA: la consumen la PWA y el agente de Microsoft 365 Copilot."""
import hmac
import os
import re
import secrets
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from finanzas_core import ErrorInterpretacion, FinanzasGPA, NoEncontrado, Repositorio, crear_motor, fabrica_sesiones
from finanzas_core.ahorro import PlanAhorro
from finanzas_core.categorias import todas_las_categorias
from finanzas_core.endeudamiento import Diagnostico, ORDEN_NIVEL
from finanzas_core.gastos import Resumen, rango_mes

from . import esquemas as e
from finanzas_core.modelos import Cuenta

from .auth import LimiteIntentos, UsuarioActual, emitir_token, hash_clave, modo, usuario_actual, verificar_clave

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

app = FastAPI(
    title="Finanzas GPA",
    version="0.1.0",
    description="Control de gastos, alertas de sobreendeudamiento y plan de ahorro/inversión (COP, Colombia). "
                "Todos los montos son pesos colombianos enteros.",
)
origenes = [o.strip() for o in os.environ.get("CORS_ORIGENES", "").split(",") if o.strip()]
if origenes:
    app.add_middleware(CORSMiddleware, allow_origins=origenes, allow_methods=["*"], allow_headers=["*"])

_motor = crear_motor()
_Sesion = fabrica_sesiones(_motor)


def finanzas(u: UsuarioActual = Depends(usuario_actual)) -> Iterator[FinanzasGPA]:
    with _Sesion() as s:
        repo = Repositorio(s, u.id)
        repo.usuario(u.nombre)
        yield FinanzasGPA(repo)


def _periodo(periodo: Optional[str]) -> Optional[str]:
    if periodo and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periodo):
        raise HTTPException(422, "periodo debe tener formato AAAA-MM")
    return periodo


def _cop(v: int) -> str:
    return f"${v:,.0f}".replace(",", ".")


api = APIRouter(prefix="/api")


# ------------------------------------------------------------------- perfil
@api.get("/perfil", response_model=e.PerfilSalida, operation_id="obtenerPerfil",
         summary="Ver el perfil financiero (ingreso, ahorro disponible, perfil de riesgo)")
def obtener_perfil(f: FinanzasGPA = Depends(finanzas)):
    return f.perfil()


@api.put("/perfil", response_model=e.PerfilSalida, operation_id="actualizarPerfil",
         summary="Actualizar ingreso mensual, ahorro disponible o perfil de riesgo")
def actualizar_perfil(datos: e.PerfilEntrada, f: FinanzasGPA = Depends(finanzas)):
    return f.perfil(**datos.model_dump(exclude_none=True))


# -------------------------------------------------------------- movimientos
@api.post("/movimientos/interpretar", response_model=e.InterpretacionSalida, operation_id="interpretarMovimiento",
          summary="Interpretar una frase de gasto/ingreso SIN guardarla (para confirmar con el usuario)")
def interpretar_movimiento(datos: e.TextoEntrada, f: FinanzasGPA = Depends(finanzas)):
    try:
        i = f.interpretar(datos.texto)
    except ErrorInterpretacion as ex:
        raise HTTPException(422, str(ex)) from ex
    return e.InterpretacionSalida(
        **i.__dict__,
        mensaje=f"Entendí: {i.tipo} de {_cop(i.monto)} en {i.categoria} el {i.fecha:%d/%m/%Y}. ¿Lo registro?")


@api.post("/movimientos", response_model=e.RegistroSalida, status_code=201, operation_id="registrarMovimiento",
          summary="Registrar un gasto o ingreso (frase libre o campos explícitos)")
def registrar_movimiento(datos: e.MovimientoEntrada, f: FinanzasGPA = Depends(finanzas)):
    campos = datos.model_dump(exclude_none=True, exclude={"texto"})
    try:
        if datos.texto:
            mov, avisos = f.registrar_texto(datos.texto, **campos)
        elif datos.monto:
            mov, avisos = f.registrar(**{"tipo": "gasto", **campos}), []
        else:
            raise HTTPException(422, "Envía 'texto' o 'monto'")
    except (ErrorInterpretacion, ValueError) as ex:
        raise HTTPException(422, str(ex)) from ex
    alertas = [a for a in f.alertas() if a.nivel != "verde"]
    msg = f"Registré {mov.tipo} de {_cop(mov.monto)} en {mov.categoria} ({mov.fecha:%d/%m/%Y})."
    if alertas:
        msg += f" Ojo: {alertas[0].mensaje}"
    return e.RegistroSalida(movimiento=e.MovimientoSalida.model_validate(mov), advertencias=avisos,
                            alertas=alertas, mensaje=msg)


@api.get("/movimientos", response_model=list[e.MovimientoSalida], operation_id="listarMovimientos",
         summary="Listar movimientos (por mes AAAA-MM o los más recientes)")
def listar_movimientos(periodo: Optional[str] = Query(None, description="Mes AAAA-MM"),
                       limite: int = Query(50, ge=1, le=500), f: FinanzasGPA = Depends(finanzas)):
    desde = hasta = None
    if _periodo(periodo):
        desde, hasta = rango_mes(periodo)
    return f.repo.movimientos(desde, hasta, limite)


@api.delete("/movimientos/{movimiento_id}", status_code=204, operation_id="eliminarMovimiento",
            summary="Eliminar un movimiento")
def eliminar_movimiento(movimiento_id: int, f: FinanzasGPA = Depends(finanzas)):
    f.repo.eliminar_movimiento(movimiento_id)
    return Response(status_code=204)


# ------------------------------------------------------------ análisis
@api.get("/resumen", response_model=Resumen, operation_id="obtenerResumen",
         summary="Resumen del mes: ingresos, gastos, balance y gasto por categoría vs presupuesto")
def obtener_resumen(periodo: Optional[str] = Query(None, description="Mes AAAA-MM; por defecto el actual"),
                    f: FinanzasGPA = Depends(finanzas)):
    return f.resumen(_periodo(periodo))


@api.get("/endeudamiento", response_model=Diagnostico, operation_id="diagnosticarEndeudamiento",
         summary="Semáforo de sobreendeudamiento con indicadores y alertas")
def diagnosticar_endeudamiento(f: FinanzasGPA = Depends(finanzas)):
    return f.diagnostico()


@api.get("/estrategia-deudas", operation_id="compararEstrategiasDeuda",
         summary="Comparar método avalancha vs bola de nieve para pagar las deudas")
def estrategia_deudas(pago_extra_mensual: int = Query(0, ge=0, description="Dinero extra al mes en COP"),
                      f: FinanzasGPA = Depends(finanzas)):
    return f.estrategia_deudas(pago_extra_mensual)


@api.get("/alertas", response_model=e.AlertasSalida, operation_id="obtenerAlertas",
         summary="Alertas activas: sobreendeudamiento, presupuesto excedido, déficit, fondo de emergencia")
def obtener_alertas(f: FinanzasGPA = Depends(finanzas)):
    alertas = f.alertas()
    nivel = max((a.nivel for a in alertas), key=ORDEN_NIVEL.get, default="verde")
    msg = "Sin alertas: vas bien." if not alertas else f"Tienes {len(alertas)} alerta(s). La principal: {alertas[0].mensaje}"
    return e.AlertasSalida(nivel_general=nivel, alertas=alertas, mensaje=msg)


@api.get("/plan-ahorro", response_model=PlanAhorro, operation_id="obtenerPlanAhorro",
         summary="Plan de ahorro por pasos y portafolio diversificado ilustrativo según el perfil de riesgo")
def obtener_plan_ahorro(f: FinanzasGPA = Depends(finanzas)):
    return f.plan_ahorro()


# ---------------------------------------------------------- presupuestos
@api.get("/presupuestos", response_model=dict[str, int], operation_id="listarPresupuestos",
         summary="Presupuestos mensuales por categoría")
def listar_presupuestos(f: FinanzasGPA = Depends(finanzas)):
    return f.repo.presupuestos()


@api.put("/presupuestos", response_model=dict[str, int], operation_id="fijarPresupuesto",
         summary="Fijar (o con 0 eliminar) el presupuesto mensual de una categoría")
def fijar_presupuesto(datos: e.PresupuestoEntrada, f: FinanzasGPA = Depends(finanzas)):
    f.fijar_presupuesto(datos.categoria, datos.monto_mensual)
    return f.repo.presupuestos()


@api.get("/categorias", operation_id="listarCategorias", summary="Categorías disponibles")
def listar_categorias():
    return {"gasto": todas_las_categorias("gasto"), "ingreso": todas_las_categorias("ingreso")}


# ---------------------------------------------------------------- deudas
@api.get("/deudas", response_model=list[e.DeudaSalida], operation_id="listarDeudas", summary="Listar deudas")
def listar_deudas(f: FinanzasGPA = Depends(finanzas)):
    return f.repo.deudas()


@api.post("/deudas", response_model=e.DeudaSalida, status_code=201, operation_id="registrarDeuda",
          summary="Registrar una deuda (tarjeta, crédito, libranza, etc.)")
def registrar_deuda(datos: e.DeudaEntrada, f: FinanzasGPA = Depends(finanzas)):
    return f.agregar_deuda(**datos.model_dump())


@api.patch("/deudas/{deuda_id}", response_model=e.DeudaSalida, operation_id="actualizarDeuda",
           summary="Actualizar saldo, cuota o tasa de una deuda")
def actualizar_deuda(deuda_id: int, datos: e.DeudaCambio, f: FinanzasGPA = Depends(finanzas)):
    campos = datos.model_dump(exclude_none=True)
    if campos.get("tasa_ea", 0) > 1.5:
        campos["tasa_ea"] /= 100
    return f.repo.actualizar_deuda(deuda_id, **campos)


@api.delete("/deudas/{deuda_id}", status_code=204, operation_id="eliminarDeuda", summary="Eliminar una deuda")
def eliminar_deuda(deuda_id: int, f: FinanzasGPA = Depends(finanzas)):
    f.repo.eliminar_deuda(deuda_id)
    return Response(status_code=204)


# ----------------------------------------------------------------- metas
@api.get("/metas", response_model=list[e.MetaSalida], operation_id="listarMetas",
         summary="Metas de ahorro con progreso y ahorro mensual necesario")
def listar_metas(f: FinanzasGPA = Depends(finanzas)):
    return f.metas()


@api.post("/metas", response_model=list[e.MetaSalida], status_code=201, operation_id="crearMeta",
          summary="Crear una meta de ahorro")
def crear_meta(datos: e.MetaEntrada, f: FinanzasGPA = Depends(finanzas)):
    f.agregar_meta(**datos.model_dump())
    return f.metas()


@api.post("/metas/{meta_id}/abonos", response_model=list[e.MetaSalida], operation_id="abonarMeta",
          summary="Sumar (o restar) dinero ahorrado a una meta")
def abonar_meta(meta_id: int, datos: e.AbonoEntrada, f: FinanzasGPA = Depends(finanzas)):
    f.repo.abonar_meta(meta_id, datos.monto)
    return f.metas()


@api.delete("/metas/{meta_id}", status_code=204, operation_id="eliminarMeta", summary="Eliminar una meta")
def eliminar_meta(meta_id: int, f: FinanzasGPA = Depends(finanzas)):
    f.repo.eliminar_meta(meta_id)
    return Response(status_code=204)


app.include_router(api)


# --------------------------------------------- inicio de sesión propio (AUTH_MODO=local)
_intentos = LimiteIntentos()
_HASH_FALSO = hash_clave(secrets.token_hex(8))  # iguala tiempos cuando el usuario no existe


def _exigir_modo_local():
    if modo() != "local":
        raise HTTPException(404, "No disponible en este modo de autenticación")


@app.post("/auth/registro", include_in_schema=False, status_code=201)
def registrar_cuenta(datos: e.RegistroEntrada):
    _exigir_modo_local()
    codigo = os.environ.get("REGISTRO_CODIGO", "")
    if codigo and not hmac.compare_digest(datos.codigo or "", codigo):
        raise HTTPException(403, "Código de invitación incorrecto")
    usuario = datos.usuario.strip().lower()
    with _Sesion() as s:
        if s.get(Cuenta, usuario):
            raise HTTPException(409, "Ese usuario ya existe")
        s.add(Cuenta(usuario=usuario, clave_hash=hash_clave(datos.clave)))
        s.commit()
    return {"token": emitir_token(usuario), "usuario": usuario}


@app.post("/auth/ingreso", include_in_schema=False)
def ingresar(datos: e.IngresoEntrada):
    _exigir_modo_local()
    usuario = datos.usuario.strip().lower()
    if _intentos.bloqueado(usuario):
        raise HTTPException(429, "Demasiados intentos. Espera 5 minutos.")
    with _Sesion() as s:
        cuenta = s.get(Cuenta, usuario)
    if not verificar_clave(datos.clave, cuenta.clave_hash if cuenta else _HASH_FALSO) or not cuenta:
        _intentos.fallo(usuario)
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    _intentos.limpiar(usuario)
    return {"token": emitir_token(usuario), "usuario": usuario}


@app.exception_handler(NoEncontrado)
def _no_encontrado(_, ex: NoEncontrado):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": str(ex)}, status_code=404)


# ------------------------------------------------------------- públicos
@app.get("/salud", include_in_schema=False)
def salud():
    return {"ok": True, "fecha": date.today().isoformat()}


@app.get("/config.json", include_in_schema=False)
def config_pwa():
    """Configuración pública para que la PWA inicie sesión con MSAL."""
    client_id = os.environ.get("ENTRA_CLIENT_ID", "")
    return {
        "modo": modo(),
        "registroConCodigo": bool(os.environ.get("REGISTRO_CODIGO")),
        "clientId": os.environ.get("ENTRA_SPA_CLIENT_ID", client_id),
        "tenantId": os.environ.get("ENTRA_TENANT_ID", ""),
        "scope": os.environ.get("ENTRA_SCOPE", f"api://{client_id}/access_as_user" if client_id else ""),
    }


WEB = RAIZ / "web"
if WEB.exists():
    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        # El service worker debe servirse desde la raíz para controlar toda la app.
        return FileResponse(WEB / "sw.js", media_type="application/javascript",
                            headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
