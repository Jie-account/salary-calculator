@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw -B "%~dp0app.py"
) else (
    python -B "%~dp0app.py"
)
