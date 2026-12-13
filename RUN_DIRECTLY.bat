@echo off
cd /d "%~dp0"
where pyw >nul 2>&1 && (start "" pyw -3 "%~dp0pomodoro.py" & exit /b)
where pythonw >nul 2>&1 && (start "" pythonw "%~dp0pomodoro.py" & exit /b)
python "%~dp0pomodoro.py"
pause
