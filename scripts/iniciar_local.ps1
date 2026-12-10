# Inicia Finanzas GPA en este PC (http://localhost:8040).
# Crea el entorno virtual fuera de OneDrive la primera vez.
param([int]$Puerto = 8040, [switch]$Red)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $env:LOCALAPPDATA "FinanzasGPA\venv"
$py = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "Creando entorno virtual en $venv ..."
    py -3.12 -m venv $venv
    & $py -m pip install --upgrade pip
    & $py -m pip install -e "$raiz[api,dev]"
}
if (-not (Test-Path (Join-Path $raiz ".env"))) {
    Copy-Item (Join-Path $raiz ".env.example") (Join-Path $raiz ".env")
    Write-Host "Se creó .env (modo local, sin inicio de sesión)."
}
# -Red permite abrirla desde el celular en la misma Wi-Fi (http://<IP-de-este-PC>:8040)
$hostIp = if ($Red) { "0.0.0.0" } else { "127.0.0.1" }
Set-Location $raiz
& $py -m uvicorn api.main:app --host $hostIp --port $Puerto --reload
