@echo off
rem Abre o maphack; os argumentos sao repassados (ex.: run --pid 1234).
setlocal
cd /d "%~dp0"
python -m poe2mh %*
