@echo off
cd /d "%~dp0"
docker compose down
echo EVIDENCECHAIN stopped. PostgreSQL data is retained.
pause
