@echo off
cd /d "%~dp0"
docker compose up -d --build
if errorlevel 1 (
  echo Startup failed. Make sure Docker Desktop is running and see README.md.
  pause
  exit /b 1
)
echo EVIDENCECHAIN is starting at http://127.0.0.1:8089
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { if ((Invoke-RestMethod 'http://127.0.0.1:8089/api/health' -TimeoutSec 2).status -eq 'ok') { exit 0 } } catch {} ; Start-Sleep -Seconds 1 }; exit 1"
if errorlevel 1 (
  echo The app is still initializing. Run docker compose logs app for details.
)
start "" http://127.0.0.1:8089
pause
