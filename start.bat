@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "TCL_LIBRARY="
set "TK_LIBRARY="
if exist "runtime\python.exe" (
    "runtime\python.exe" -E -s -B cf_check.py %*
    goto finish
)
py -3 -c "import sys,tkinter;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B cf_check.py %*
    goto finish
)
python -c "import sys,tkinter;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
    python -B cf_check.py %*
    goto finish
)
echo Python 3.10+ with Tcl/Tk required. Use the portable ZIP or install Python from python.org.
pause
exit /b 1
:finish
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0
