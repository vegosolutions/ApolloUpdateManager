@echo off
setlocal
if "%~1"=="" goto interativo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp004-gerar-dados-json.ps1" %*
goto resultado
:interativo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp004-gerar-dados-json.ps1" -Interativo
:resultado
set "resultado=%errorlevel%"
echo.
echo Codigo de saida: %resultado%
echo Pressione qualquer tecla para fechar.
pause >nul
exit /b %resultado%
