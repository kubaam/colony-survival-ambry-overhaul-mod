@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0client\install.ps1" -Remove
pause
