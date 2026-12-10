@echo off
REM Verifica preturile, scrie in log.txt si actualizeaza raportul. Folosit de programare.
cd /d "%~dp0"
echo ===== %date% %time% >> log.txt
venv\Scripts\python.exe -u price_tracker.py check >> log.txt 2>&1
venv\Scripts\python.exe -u price_tracker.py report >> log.txt 2>&1
