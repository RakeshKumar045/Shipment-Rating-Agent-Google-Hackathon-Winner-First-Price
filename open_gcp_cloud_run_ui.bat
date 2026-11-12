@echo off
echo ============================================================================
echo Connecting to LIVE Google Cloud Run Server:
echo   Cloud Run : https://shipment-rating-agent-828994036889.us-central1.run.app
echo   Browser   : http://127.0.0.1:8088/
echo ============================================================================
start http://127.0.0.1:8088/
.\.venv\Scripts\python.exe cloud_run_auth_proxy.py
