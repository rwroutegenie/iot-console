@echo off
rem Double-click to build the app and its installer into the "compiled" folder.
rem Options are passed on, for example: build_windows.bat -Clean
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_windows.ps1" %*
set RESULT=%ERRORLEVEL%
echo.
pause
exit /b %RESULT%
