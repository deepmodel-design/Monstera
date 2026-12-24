@echo off
setlocal
if not defined LOCALAPPDATA exit /b 2
py -3.13 "%~dp0trader_package.py" deactivate --root "%LOCALAPPDATA%\MonsteraTraderViewer"
exit /b %ERRORLEVEL%
