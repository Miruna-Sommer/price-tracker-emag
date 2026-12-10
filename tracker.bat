@echo off
REM Scurtatura: "tracker check" in loc de "venv\Scripts\python price_tracker.py check"
"%~dp0venv\Scripts\python.exe" "%~dp0price_tracker.py" %*
