@echo off
REM Lance la construction de l'ISO sous Windows (Docker Desktop).
REM Usage : iso\build.cmd             ISO de production
REM         iso\build.cmd -TestUnattended
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" %*
