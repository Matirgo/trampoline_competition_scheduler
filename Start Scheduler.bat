@echo off
rem Starts the Trampoline Competition Scheduler app in your browser. It runs on this computer only.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m trampoline_scheduler.app
if errorlevel 1 pause
