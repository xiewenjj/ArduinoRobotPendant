@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if not errorlevel 1 (
    python robot_arm_studio.py
) else (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 robot_arm_studio.py
    ) else (
        echo Python 3.10+ was not found. Please install Python and select Tcl/Tk.
        pause
    )
)
if errorlevel 1 pause
