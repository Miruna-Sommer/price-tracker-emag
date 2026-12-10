@echo off
REM Instaleaza tot ce trebuie (o singura data). Dublu-clic pe el.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python nu e instalat. Descarca-l de pe https://www.python.org/downloads/
  echo si bifeaza "Add Python to PATH" la instalare.
  pause & exit /b 1
)
if not exist venv %PY% -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip >nul
venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
echo Gata! Acum poti folosi: tracker add "LINK"   si   tracker check
pause
