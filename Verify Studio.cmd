@echo off
cd /d "%~dp0"
set "TEMP=%~dp0temp"
set "TMP=%TEMP%"
if not exist "%TEMP%" mkdir "%TEMP%"
py -3 verify.py
pause
