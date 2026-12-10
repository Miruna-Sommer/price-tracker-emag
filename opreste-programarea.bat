@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command "Unregister-ScheduledTask -TaskName 'PriceTracker' -Confirm:$false"
echo Programarea a fost oprita.
pause
