# Finanzas GPA

App multiusuario de finanzas personales (Colombia, COP):

- **Control de gastos**: registro por frase ("45 mil en mercado ayer"), categorías automáticas, presupuestos.
- **Alertas de sobreendeudamiento**: semáforo por razón cuota/ingreso (< 30 % verde, 30–40 % amarillo, > 40 % rojo), deuda de consumo, tasas altas, deuda informal, déficit, fondo de emergencia.
- **Salida de deudas**: simulación avalancha vs. bola de nieve.
- **Ahorro e inversión diversificada**: plan por pasos (fondo de emergencia → deudas caras → invertir) y portafolios ilustrativos por perfil (CDT, FIC, pensión voluntaria/AFC, renta variable local y global). Contenido educativo; la app no mueve dinero.
- **Microsoft 365 Copilot**: agente declarativo que llama a la API (registrar, resumir, alertar, planear).
- **Varios PC y celular**: PWA instalable servida por la misma API en Azure.

```
Copilot (agente + plugin OAuth) ─┐
PWA (celular / PC) ──────────────┼─> FastAPI (api/) ─> finanzas_core (src/) ─> PostgreSQL | SQLite
Scripts Python ──────────────────┘
```

## Usar en este PC

```powershell
.\scripts\iniciar_local.ps1
```

Abre http://localhost:8040. En modo local (`AUTH_MODO=dev`) no hay inicio de sesión y los datos quedan en `%LOCALAPPDATA%\FinanzasGPA\finanzas.db` (fuera de OneDrive). Con `-Red` se puede abrir desde el celular en la misma Wi-Fi. La documentación interactiva de la API está en http://localhost:8040/docs.

Pruebas:

```powershell
& "$env:LOCALAPPDATA\FinanzasGPA\venv\Scripts\python.exe" -m pytest
```

## Usar la librería desde Python

```python
from finanzas_core import abrir

with abrir("sqlite:///mis_finanzas.db", "yo") as f:
    f.perfil(ingreso_mensual=4_500_000, ahorro_liquido=1_000_000, perfil_riesgo="moderado")
    f.registrar_texto("1,2 millones arriendo")
    f.agregar_deuda("Tarjeta", saldo=3_000_000, cuota_mensual=300_000, tasa_ea=0.29, tipo="tarjeta")
    print(f.diagnostico().nivel, [a.mensaje for a in f.alertas()])
    print(f.plan_ahorro().pasos)
```

## Publicar gratis en Render + Neon (sin Azure ni permisos de administrador)

1. **Base de datos (Neon)**: crea una cuenta en https://neon.tech, un proyecto (región AWS US East/West) y copia la *connection string* (`postgresql://...?sslmode=require`).
2. **App (Render)**: crea una cuenta en https://render.com entrando con GitHub → **New → Blueprint** → elige el repositorio `finanzas-gpa`. Render lee `render.yaml` y pide:
   - `DATABASE_URL`: la cadena de Neon.
   - `REGISTRO_CODIGO`: un código que solo darás a quienes quieras que se registren.
3. Al terminar, la app queda en `https://finanzas-gpa-xxxx.onrender.com`. Ábrela en cualquier PC o celular, pulsa *Regístrate* y crea tu usuario (con el código).
4. Cada `git push` a `main` vuelve a desplegar automáticamente.

Plan gratuito: el servicio se duerme tras 15 min sin uso; el primer ingreso después tarda cerca de un minuto. En este modo (`AUTH_MODO=local`) Copilot no se conecta: Copilot requiere el modo `entra`.

## Publicar en Azure con Microsoft 365 (una vez)

1. **Registrar la app en Microsoft Entra ID** (portal.azure.com → Entra ID → Registros de aplicaciones → Nuevo):
   - Tipo de cuenta: solo este directorio.
   - *Exponer una API*: URI `api://<client-id>` y scope `access_as_user`.
   - *Autenticación* → plataforma **SPA** con la URL de la app (`https://<nombre>-app.azurewebsites.net/`).
   - *Certificados y secretos*: crea un secreto (lo usará Copilot para OAuth).
   - *Autenticación* → agrega la URI de redirección web `https://teams.microsoft.com/api/platform/v1.0/oAuthRedirect`.
2. **Desplegar en Azure** (crea App Service B1 + PostgreSQL B1ms; tiene costo mensual):
   ```powershell
   az login
   .\scripts\desplegar_azure.ps1 -Nombre finanzas-gpa -TenantId <tenant-id> -ClientId <client-id>
   ```
   Actualizaciones posteriores: el mismo comando con `-SoloCodigo`.
3. **Registrar OAuth para Copilot**: [Portal para desarrolladores de Teams](https://dev.teams.microsoft.com) → Herramientas → Registro de clientes OAuth. Usa el client id y secreto del paso 1, URL base de la API, endpoints `https://login.microsoftonline.com/<tenant>/oauth2/v2.0/authorize` y `/token`, scope `api://<client-id>/access_as_user`. Copia el *OAuth client registration ID*.
4. **Empaquetar el agente**: en `.env` pon `COPILOT_API_URL`, `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `COPILOT_OAUTH_REFERENCE_ID` y ejecuta:
   ```powershell
   & "$env:LOCALAPPDATA\FinanzasGPA\venv\Scripts\python.exe" scripts\empaquetar_copilot.py
   ```
   Carga `copilot\build\finanzas-gpa-copilot.zip` en Teams (Aplicaciones → Administrar → Cargar una aplicación personalizada) o pídelo al administrador de Microsoft 365. Requiere licencia de Microsoft 365 Copilot y que la organización permita agentes personalizados.
5. **Celular**: abre la URL en el navegador e "Instalar app" / "Agregar a pantalla de inicio".

## Estructura

| Ruta | Contenido |
|---|---|
| `src/finanzas_core/` | Librería: `parser_texto`, `categorias`, `gastos`, `endeudamiento`, `ahorro`, `alertas`, `repositorio`, `servicio` (fachada `FinanzasGPA`) |
| `api/` | FastAPI + autenticación Entra ID (`auth.py`) |
| `web/` | PWA (HTML/CSS/JS sin dependencias, service worker) |
| `copilot/plantillas/` | Agente declarativo, instrucciones, plugin, manifiesto, íconos |
| `scripts/` | Arranque local, despliegue Azure, empaquetado Copilot, íconos |
| `tests/` | Pruebas de librería y API (incluye aislamiento entre usuarios) |

## Notas

- Los umbrales de alerta están en `src/finanzas_core/endeudamiento.py` (constantes al inicio).
- La base se crea sola al arrancar; si más adelante cambian los modelos, conviene introducir migraciones (Alembic).
- Las finanzas nunca se guardan en la caché del service worker; solo el "cascarón" de la app.
