@echo off
cd /d "%~dp0"
python -m apollo_manager --atualizar
if errorlevel 1 pause
