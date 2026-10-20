@echo off
REM Instalador de SPAE para Windows: ejecuta instalar.ps1 sin cambiar la politica de PowerShell.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
