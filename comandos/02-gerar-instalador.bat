@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp002-gerar-instalador.ps1" %*
set "resultado=%errorlevel%"
echo.
echo Codigo de saida: %resultado%
echo Pressione qualquer tecla para fechar.
pause >nul
exit /b %resultado%
