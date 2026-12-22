@echo off
setlocal
cd /d "%~dp0.."
echo [Apollo Update Manager] Gerando executavel e instalador para Windows x64...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0gerar-instalador.ps1"
if errorlevel 1 (
  echo.
  echo Falha no build. Confira as mensagens acima.
  pause
  exit /b 1
)
echo.
echo Build encerrado. Consulte dist\instalador\ e dist\ApolloUpdateManager\.
pause
