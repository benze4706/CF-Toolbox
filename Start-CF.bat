@echo off
setlocal
cd /d "%~dp0"
set "QT_PLUGIN_PATH=%~dp0PySide6\plugins"
set "QT_QPA_PLATFORM_PLUGIN_PATH=%~dp0PySide6\plugins\platforms"
set "QT_QPA_PLATFORM=windows"
set "PATH=%~dp0PySide6;%~dp0shiboken6;%PATH%"
if exist "runtime\python.exe" (
  "runtime\python.exe" -E -s -B desktop.py
) else (
  py -3 -B desktop.py
)
if errorlevel 1 pause
