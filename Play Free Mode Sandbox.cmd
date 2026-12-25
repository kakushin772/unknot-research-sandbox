@echo off
setlocal
if not defined KNOT_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "KNOT_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined KNOT_PYTHON if exist "%~dp0..\FreeModeRuntime\Scripts\python.exe" set "KNOT_PYTHON=%~dp0..\FreeModeRuntime\Scripts\python.exe"
if not defined KNOT_PYTHON set "KNOT_PYTHON=python"
"%KNOT_PYTHON%" -I -B "%~dp0start.py" %*
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
