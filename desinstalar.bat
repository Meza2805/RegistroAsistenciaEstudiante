@echo off
REM Desinstala SPAE. Use "desinstalar.bat -Purgar" para borrar tambien la base de datos.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desinstalar.ps1" %*
pause
