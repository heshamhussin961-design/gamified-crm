@echo off
cd /d "%~dp0"
".local-crm\venv\Scripts\python.exe" "deploy\local-construction\start.py"
if errorlevel 1 pause
