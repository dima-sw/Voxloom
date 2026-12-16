@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Windows.ps1" Diagnostics %*
if errorlevel 1 pause
