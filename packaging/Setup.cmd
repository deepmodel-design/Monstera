@echo off
setlocal
if not defined LOCALAPPDATA exit /b 2
if "%~1"=="" goto usage
if "%~2"=="" goto usage
py -3.13 "%~dp0viewer_package.py" install --root "%LOCALAPPDATA%\MonsteraLabViewer" --package "%~f1" --approved-sha256 "%~2"
exit /b %ERRORLEVEL%
:usage
echo Usage: Setup.cmd approved-viewer.pyz independently-approved-SHA256
echo Requires trusted Python 3.13 and reviewed installer source.
exit /b 2
