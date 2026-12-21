@echo off
setlocal
cd /d "%~dp0"
echo Building Veloce Launcher...
py -m PyInstaller --noconfirm --onefile --windowed --name "Veloce Launcher" --icon "assets\icon.ico" --add-data "web;web" --add-data "assets;assets" --collect-all minecraft_launcher_lib --collect-all webview main.py
if %errorlevel% neq 0 (
  echo Build failed.
  exit /b %errorlevel%
)
echo.
echo Done. EXE: dist\Veloce Launcher.exe
