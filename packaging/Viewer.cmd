@echo off
setlocal
if not defined LOCALAPPDATA exit /b 2
py -3.13 "%~dp0viewer_package.py" launch --root "%LOCALAPPDATA%\MonsteraLabViewer" -- --open
exit /b %ERRORLEVEL%
