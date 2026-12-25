@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing_python
".venv\Scripts\python.exe" -m app.main
if errorlevel 1 goto failed
goto end

:missing_python
echo Python virtual environment was not found.
echo Run this file from the project folder after installing dependencies.
pause
goto end

:failed
echo The application failed to start. Read the error above.
pause

:end
