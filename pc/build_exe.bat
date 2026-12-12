@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ArmTwinStudio robot_arm_studio.py
if errorlevel 1 pause
if exist config.json copy /y config.json dist\config.json >nul
 echo.
 echo EXE output: dist\ArmTwinStudio.exe
 echo Keep config.json beside the EXE to customize dimensions and joint limits.
 pause
