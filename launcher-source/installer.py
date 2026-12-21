from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
import winreg

import webview

APP_NAME = "Veloce Launcher"
EXE_NAME = "Veloce Launcher.exe"
SETUP_TITLE = "Установка Veloce Launcher"
DEFAULT_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "VeloceLauncher"


def resource_path(*parts: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent
    return base.joinpath(*parts)


def find_payload() -> Path:
    candidates = [
        resource_path("payload", EXE_NAME),
        resource_path(EXE_NAME),
        resource_path("dist", EXE_NAME),
        Path(__file__).resolve().parent / "dist" / EXE_NAME,
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError("Не найден файл Veloce Launcher.exe внутри установщика.")


def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def run_powershell(script: str) -> None:
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def create_shortcut(link_path: Path, target: Path, workdir: Path, description: str) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    script = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut({ps_quote(str(link_path))})
$Shortcut.TargetPath = {ps_quote(str(target))}
$Shortcut.WorkingDirectory = {ps_quote(str(workdir))}
$Shortcut.Description = {ps_quote(description)}
$Shortcut.IconLocation = {ps_quote(str(target))}
$Shortcut.Save()
"""
    run_powershell(script)


def register_uninstall(install_dir: Path, exe_path: Path, uninstall_cmd: str) -> None:
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\VeloceLauncher"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "1.0.0")
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Veloce")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(exe_path))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, uninstall_cmd)
        winreg.SetValueEx(key, "QuietUninstallString", 0, winreg.REG_SZ, uninstall_cmd + " --silent")
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def desktop_dir() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def start_menu_dir() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Veloce Launcher"


def do_install(install_dir: Path, make_desktop: bool, make_startmenu: bool) -> dict:
    payload = find_payload()
    install_dir.mkdir(parents=True, exist_ok=True)
    target_exe = install_dir / EXE_NAME
    shutil.copy2(payload, target_exe)

    uninst = install_dir / "Uninstall Veloce Launcher.cmd"
    uninst.write_text(
        "@echo off\r\n"
        "setlocal\r\n"
        "echo Удаление Veloce Launcher...\r\n"
        "taskkill /IM \"Veloce Launcher.exe\" /F >nul 2>nul\r\n"
        "timeout /t 1 /nobreak >nul\r\n"
        "reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\VeloceLauncher\" /f >nul 2>nul\r\n"
        "del \"%USERPROFILE%\\Desktop\\Veloce Launcher.lnk\" >nul 2>nul\r\n"
        "rmdir /s /q \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Veloce Launcher\" >nul 2>nul\r\n"
        "cd /d \"%TEMP%\"\r\n"
        "rmdir /s /q \"%~dp0\" >nul 2>nul\r\n"
        "echo Готово.\r\n",
        encoding="utf-8",
    )
    uninstall_cmd = f'"{uninst}"'
    register_uninstall(install_dir, target_exe, uninstall_cmd)

    if make_startmenu:
        sm = start_menu_dir()
        create_shortcut(sm / f"{APP_NAME}.lnk", target_exe, install_dir, APP_NAME)
        create_shortcut(sm / "Удалить Veloce Launcher.lnk", uninst, install_dir, "Удалить Veloce Launcher")
    if make_desktop:
        create_shortcut(desktop_dir() / f"{APP_NAME}.lnk", target_exe, install_dir, APP_NAME)

    return {"exe": str(target_exe), "dir": str(install_dir), "uninstall": str(uninst)}


class Api:
    def __init__(self) -> None:
        self._window: webview.Window | None = None

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    def get_defaults(self) -> dict:
        return {"install_dir": str(DEFAULT_DIR), "app_name": APP_NAME}

    def browse_folder(self, current: str = "") -> str:
        try:
            initial = str(current or DEFAULT_DIR)
            result = self._window.create_file_dialog(webview.FOLDER_DIALOG, directory=initial) if self._window else None
            if not result:
                return ""
            if isinstance(result, (list, tuple)):
                return str(result[0]) if result else ""
            return str(result)
        except Exception:
            return ""

    def install(self, payload: dict | None = None) -> dict:
        try:
            payload = payload or {}
            install_dir = Path(str(payload.get("install_dir") or DEFAULT_DIR)).expanduser()
            make_desktop = bool(payload.get("desktop", True))
            make_startmenu = bool(payload.get("startmenu", True))
            launch_after = bool(payload.get("launch_after", True))
            result = do_install(install_dir, make_desktop, make_startmenu)
            if launch_after:
                try:
                    subprocess.Popen([result["exe"]], cwd=result["dir"], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                except Exception:
                    pass
            return {"ok": True, **result}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def close_window(self) -> None:
        try:
            if self._window:
                self._window.destroy()
        except Exception:
            pass


def main() -> None:
    html_path = resource_path("installer_ui.html")
    if not html_path.exists():
        html_path = Path(__file__).resolve().parent / "installer_ui.html"
    api = Api()
    window = webview.create_window(
        SETUP_TITLE,
        url=html_path.as_uri(),
        js_api=api,
        width=1040,
        height=700,
        min_size=(900, 640),
        background_color="#11151b",
        resizable=True,
    )
    api.set_window(window)
    icon = resource_path("assets", "icon.ico")
    webview.start(debug=False, icon=str(icon) if icon.exists() else None)


if __name__ == "__main__":
    main()
