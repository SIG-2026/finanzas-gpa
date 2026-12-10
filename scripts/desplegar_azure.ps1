# Despliega Finanzas GPA en Azure: App Service (Linux, Python 3.12) + PostgreSQL Flexible.
# Requisitos: Azure CLI (az) con sesión iniciada (az login) y una suscripción con permisos.
#
#   .\scripts\desplegar_azure.ps1 -Nombre finanzas-gpa -TenantId <tenant> -ClientId <client-id-api>
#
# Ejecútalo tú: crea recursos con costo mensual (plan B1 + PostgreSQL Burstable B1ms).
param(
    [Parameter(Mandatory)] [string]$Nombre,          # prefijo único, p. ej. finanzas-gpa
    [Parameter(Mandatory)] [string]$TenantId,
    [Parameter(Mandatory)] [string]$ClientId,
    [string]$Grupo = "rg-$Nombre",
    [string]$Region = "eastus2",
    [string]$SkuApp = "B1",
    [switch]$SoloCodigo                               # solo vuelve a subir el código
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$webapp = "$Nombre-app"
$servidorPg = "$Nombre-pg"

if (-not $SoloCodigo) {
    Write-Host "1/5 Grupo de recursos $Grupo"
    az group create -n $Grupo -l $Region -o none

    Write-Host "2/5 PostgreSQL Flexible ($servidorPg)"
    $usuarioPg = "finanzasadmin"
    $clavePg = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 28 | ForEach-Object { [char]$_ }) + "!a1"
    az postgres flexible-server create -g $Grupo -n $servidorPg -l $Region `
        --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 16 `
        --admin-user $usuarioPg --admin-password $clavePg --public-access 0.0.0.0 -o none
    az postgres flexible-server db create -g $Grupo -s $servidorPg -d finanzas -o none
    $dbUrl = "postgresql://${usuarioPg}:$([uri]::EscapeDataString($clavePg))@$servidorPg.postgres.database.azure.com:5432/finanzas?sslmode=require"

    Write-Host "3/5 App Service ($webapp)"
    az appservice plan create -g $Grupo -n "$Nombre-plan" --is-linux --sku $SkuApp -o none
    az webapp create -g $Grupo -p "$Nombre-plan" -n $webapp --runtime "PYTHON:3.12" -o none
    az webapp config set -g $Grupo -n $webapp --always-on true --min-tls-version 1.2 `
        --startup-file "gunicorn -w 2 -k uvicorn.workers.UvicornWorker --timeout 120 api.main:app" -o none
    az webapp update -g $Grupo -n $webapp --https-only true -o none

    Write-Host "4/5 Configuración (variables de entorno)"
    az webapp config appsettings set -g $Grupo -n $webapp -o none --settings `
        AUTH_MODO=entra ENTRA_TENANT_ID=$TenantId ENTRA_CLIENT_ID=$ClientId `
        DATABASE_URL=$dbUrl SCM_DO_BUILD_DURING_DEPLOYMENT=true
    Write-Host "   (La clave de PostgreSQL quedó solo en la configuración del App Service.)"
}

Write-Host "5/5 Subiendo código"
$zip = Join-Path $env:TEMP "finanzas-gpa-deploy.zip"
if (Test-Path $zip) { Remove-Item $zip }
$incluir = @("api", "src", "web", "pyproject.toml", "requirements.txt") | ForEach-Object { Join-Path $raiz $_ }
Compress-Archive -Path $incluir -DestinationPath $zip
az webapp deploy -g $Grupo -n $webapp --src-path $zip --type zip -o none

$url = "https://$webapp.azurewebsites.net"
Write-Host ""
Write-Host "Listo: $url"
Write-Host "Siguiente: agrega '$url/' como URI de redirección SPA en el registro de la app de Entra ID,"
Write-Host "pon COPILOT_API_URL=$url en .env y ejecuta: python scripts\empaquetar_copilot.py"
