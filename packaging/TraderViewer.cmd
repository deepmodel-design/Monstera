@echo off
setlocal
if not defined LOCALAPPDATA exit /b 2
if "%~1"=="" goto usage
py -3.13 "%~dp0trader_package.py" launch --root "%LOCALAPPDATA%\MonsteraTraderViewer" -- --state-dir "%~f1" --open
exit /b %ERRORLEVEL%
:usage
echo Usage: TraderViewer.cmd private-fictional-state-folder
exit /b 2
