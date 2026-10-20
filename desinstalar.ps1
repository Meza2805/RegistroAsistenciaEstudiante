# Desinstala SPAE en Windows. Conserva la base de datos salvo que se use -Purgar.
# Uso: doble clic en desinstalar.bat  (o: desinstalar.bat -Purgar)
param([switch]$Purgar)

Remove-Item (Join-Path $env:LOCALAPPDATA "SPAE") -Recurse -Force -ErrorAction SilentlyContinue
foreach ($carpeta in @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))) {
    Remove-Item (Join-Path $carpeta "SPAE.lnk") -Force -ErrorAction SilentlyContinue
}

$datos = Join-Path $env:APPDATA "spae"
if ($Purgar) {
    Remove-Item $datos -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ">>> SPAE y su base de datos fueron eliminados."
} else {
    Write-Host ">>> SPAE desinstalado. Base de datos conservada en: $datos"
    Write-Host ">>> (Use desinstalar.bat -Purgar para borrarla tambien.)"
}
