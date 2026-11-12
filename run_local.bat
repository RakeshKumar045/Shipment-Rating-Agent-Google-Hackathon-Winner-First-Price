@echo off
cd /d "%~dp0"
echo Starting Shipment Rating Agent Workbench on http://127.0.0.1:8080 ...
start "" "http://127.0.0.1:8080/"
".\.venv\Scripts\python.exe" hello.py
