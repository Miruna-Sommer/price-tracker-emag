@echo off
REM Programeaza verificarea zilnica la 11:30 si la 18:00, pana pe 10 decembrie ora 12:00.
REM Ruleaza ascuns (fara fereastra), prin ruleaza-ascuns.vbs.
REM Daca laptopul e oprit/in sleep la ora respectiva, verificarea ruleaza imediat ce il pornesti.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ([char]34 + '%~dp0ruleaza-ascuns.vbs' + [char]34) -WorkingDirectory '%~dp0';" ^
  "$t1 = New-ScheduledTaskTrigger -Daily -At '11:30'; $t1.EndBoundary = '2026-12-10T12:00:00';" ^
  "$t2 = New-ScheduledTaskTrigger -Daily -At '18:00'; $t2.EndBoundary = '2026-12-10T12:00:00';" ^
  "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun;" ^
  "Register-ScheduledTask -TaskName 'PriceTracker' -Action $a -Trigger @($t1, $t2) -Settings $s -Force | Out-Null;" ^
  "Get-ScheduledTask -TaskName 'PriceTracker' | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime"
echo.
echo Programat la 11:30 si 18:00, pana pe 10 decembrie ora 12:00.
echo Pentru oprire mai devreme ruleaza opreste-programarea.bat
pause
