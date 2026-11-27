@echo off
title ClarityStock AI Launcher
echo ========================================================
echo Launching ClarityStock AI / StockPilot System...
echo ========================================================
start "ClarityStock Backend (Port 8000)" cmd /k "cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
timeout /t 3 /nobreak >nul
start "ClarityStock Frontend (Port 5179)" cmd /k "cd frontend && npm run dev -- --host 127.0.0.1 --port 5179"
timeout /t 2 /nobreak >nul
start http://127.0.0.1:5179/login
echo Done! App opened in your default browser at http://127.0.0.1:5179/login
