@echo off
rem Captura CSV de Dbus sin Docker (lanzador original adaptado). Ejemplo: Iniciar-Captura.cmd --minutos 1
setlocal
cd /d "%~dp0..\.."
set "CAPTURA_PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

py -3 -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>&1
if not errorlevel 1 goto con_py
if exist "%CAPTURA_PYTHON%" goto con_python_codex
python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>&1
if not errorlevel 1 goto con_python
echo Se necesita Python 3.8 o posterior. Descarga: https://www.python.org/downloads/windows/
pause
exit /b 1

:con_py
py -3 -X utf8 -m localizacion_buses capturar %*
goto fin

:con_python_codex
"%CAPTURA_PYTHON%" -X utf8 -m localizacion_buses capturar %*
goto fin

:con_python
python -X utf8 -m localizacion_buses capturar %*

:fin
set "CAPTURA_RESULTADO=%ERRORLEVEL%"
pause
exit /b %CAPTURA_RESULTADO%
