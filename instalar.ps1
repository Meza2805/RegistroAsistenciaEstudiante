# Instalador de SPAE para Windows 10/11 (instalacion por usuario, sin permisos de administrador).
# Uso: doble clic en instalar.bat  (o: powershell -ExecutionPolicy Bypass -File instalar.ps1)
$ErrorActionPreference = "Stop"

$Origen     = $PSScriptRoot
$Destino    = Join-Path $env:LOCALAPPDATA "SPAE\app"
$Programas  = [Environment]::GetFolderPath("Programs")
$Escritorio = [Environment]::GetFolderPath("Desktop")

Write-Host ">>> Instalando SPAE..."

# 1. Python 3.10 o superior con Tkinter
$python = $null
foreach ($candidato in @("py", "python")) {
    if (-not (Get-Command $candidato -ErrorAction SilentlyContinue)) { continue }
    $extra = @()
    if ($candidato -eq "py") { $extra = @("-3") }
    try {
        $salida = & $candidato @extra -c "import sys, tkinter; assert sys.version_info >= (3, 10); print(sys.executable)" 2>$null
    } catch {
        $salida = $null
    }
    if ($LASTEXITCODE -eq 0 -and $salida) {
        $python = ($salida | Select-Object -Last 1).Trim()
        break
    }
}
if (-not $python) {
    Write-Host ""
    Write-Host ">>> No se encontro Python 3.10+ con Tkinter." -ForegroundColor Red
    Write-Host "    Instalelo desde https://www.python.org/downloads/ marcando:"
    Write-Host "      [x] Add python.exe to PATH"
    Write-Host "      [x] tcl/tk and IDLE   (viene marcado por defecto)"
    Write-Host "    o desde una terminal:  winget install Python.Python.3.12"
    Write-Host "    Luego cierre esta ventana y vuelva a ejecutar instalar.bat"
    exit 1
}
Write-Host ">>> Python encontrado: $python"

# pythonw.exe abre la aplicacion sin ventana de consola
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"
if (-not (Test-Path $pythonw)) { $pythonw = $python }

# 2. Copiar la aplicacion (la base de datos vive aparte, en %APPDATA%\spae)
if (Test-Path $Destino) { Remove-Item $Destino -Recurse -Force }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
Copy-Item (Join-Path $Origen "main.py"), (Join-Path $Origen "database.py"), (Join-Path $Origen "version.py") $Destino
foreach ($carpeta in @("views", "assets", "cuaderno", "plantillas")) {
    Copy-Item (Join-Path $Origen $carpeta) $Destino -Recurse
}
Get-ChildItem $Destino -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

# 3. Accesos directos en el menu Inicio y en el escritorio
$shell = New-Object -ComObject WScript.Shell
foreach ($carpeta in @($Programas, $Escritorio)) {
    $acceso = $shell.CreateShortcut((Join-Path $carpeta "SPAE.lnk"))
    $acceso.TargetPath       = $pythonw
    $acceso.Arguments        = "`"$(Join-Path $Destino 'main.py')`""
    $acceso.WorkingDirectory = $Destino
    $acceso.IconLocation     = Join-Path $Destino "assets\asistencia.ico"
    $acceso.Description      = "Sistema Profesional de Asistencia Estudiantil"
    $acceso.Save()
}

Write-Host ""
Write-Host ">>> Listo. Abra SPAE desde el menu Inicio o el acceso directo del escritorio." -ForegroundColor Green
Write-Host ">>> Base de datos: $(Join-Path $env:APPDATA 'spae\asistencia_escolar.db')"
