@echo off
title Torneio Online
cd /d "%~dp0"

REM Abre o servidor Flask em uma janela separada
start "Servidor Flask" cmd /k "py app.py"

REM Espera 3 segundos para garantir que o Flask iniciou
timeout /t 3 /nobreak >nul

REM Abre o ngrok em outra janela
if exist ".\ngrok.exe" (
    start "Ngrok" cmd /k ".\ngrok.exe http 5000"
) else (
    start "Ngrok" cmd /k "ngrok http 5000"
)

echo Tudo iniciado!
pause