@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp001-compilar-programa.ps1" %*
set "resultado=%errorlevel%"
echo.
echo Codigo de saida: %resultado%
echo Pressione qualquer tecla para fechar.
pause >nul
exit /b %resultado%
