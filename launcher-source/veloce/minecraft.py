from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Callable

import minecraft_launcher_lib as mll

try:
    import requests
except Exception:
    requests = None

from .paths import APP_NAME, APP_VERSION, resource_path

USER_AGENT = "VeloceLauncher/2.2"
MIN_VERSION = (1, 8, 9)


class LaunchError(RuntimeError):
    pass


class JavaMissingError(LaunchError):
    pass


def expand_path(path: str | os.PathLike[str] | None) -> str:
    if not path:
        return ""
    raw = str(path).strip().strip('"')
    if not raw:
        return ""
    return os.path.abspath(os.path.expanduser(os.path.expandvars(raw)))


def parse_version_tuple(value: str) -> tuple[int, ...]:
    parts = []
    for piece in str(value or "").split("."):
        m = re.match(r"(\d+)", piece)
        if not m:
            break
        parts.append(int(m.group(1)))
    return tuple(parts)


def is_at_least(version: str, minimum: tuple[int, ...]) -> bool:
    vt = parse_version_tuple(version)
    if not vt:
        return False
    length = max(len(vt), len(minimum))
    vt += (0,) * (length - len(vt))
    mm = minimum + (0,) * (length - len(minimum))
    return vt >= mm


def _http_bytes(url: str, timeout: float = 20.0) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if requests is not None:
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r.content
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _json_get(url: str, timeout: float = 20.0) -> Any:
    return json.loads(_http_bytes(url, timeout).decode("utf-8"))


def _download_file(
    url: str,
    dest: Path,
    timeout: float = 60.0,
    expected_size: int | None = None,
    hashes: dict[str, Any] | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> None:
    """Download a file to a .part file, verify size and hashes, then move it into place."""
    headers = {"User-Agent": USER_AGENT}
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    hasher512 = hashlib.sha512()
    hasher1 = hashlib.sha1()
    received = 0
    total = int(expected_size or 0)

    def feed(chunk: bytes) -> None:
        nonlocal received
        if not chunk:
            return
        hasher512.update(chunk)
        hasher1.update(chunk)
        received += len(chunk)
        if progress:
            try:
                progress(received, total)
            except Exception:
                pass

    try:
        if requests is not None:
            with requests.get(url, headers=headers, timeout=timeout, stream=True) as r:
                r.raise_for_status()
                header_len = r.headers.get("content-length")
                if not total and header_len and str(header_len).isdigit():
                    total = int(header_len)
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_content(1024 * 128):
                        if chunk:
                            fh.write(chunk)
                            feed(chunk)
        else:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
                while True:
                    chunk = resp.read(1024 * 128)
                    if not chunk:
                        break
                    fh.write(chunk)
                    feed(chunk)
        if total > 0 and received != total:
            raise LaunchError(f"Файл скачан не полностью ({received} из {total} байт).")
        if expected_size and received != int(expected_size):
            raise LaunchError(f"Размер файла не совпадает с ожидаемым ({received} вместо {expected_size} байт).")
        h = hashes or {}
        want512 = str(h.get("sha512") or "").lower()
        if want512 and hasher512.hexdigest().lower() != want512:
            raise LaunchError("Контрольная сумма SHA-512 не совпадает — файл повреждён.")
        want1 = str(h.get("sha1") or "").lower()
        if want1 and hasher1.hexdigest().lower() != want1:
            raise LaunchError("Контрольная сумма SHA-1 не совпадает — файл повреждён.")
        tmp.replace(dest)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def get_system_specs() -> dict[str, Any]:
    total = 0
    try:
        import psutil  # type: ignore
        total = int(psutil.virtual_memory().total)
    except Exception:
        try:
            if os.name == "nt":
                import ctypes
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                stat = MEMORYSTATUSEX()
                stat.dwLength = ctypes.sizeof(stat)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
                total = int(stat.ullTotalPhys)
        except Exception:
            total = 0
    total_gb = round(total / (1024 ** 3), 1) if total else 0
    rec = 4
    if total_gb >= 16:
        rec = 8
    elif total_gb >= 8:
        rec = 4
    else:
        rec = 2
    cpu_name = ""
    try:
        cpu_name = platform.processor() or ""
    except Exception:
        cpu_name = ""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                cpu_name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip() or cpu_name
        except Exception:
            pass
    cpu_name = re.sub(r"\s+", " ", cpu_name).strip() or platform.machine() or "CPU"
    try:
        cores = int(os.cpu_count() or 0)
    except Exception:
        cores = 0
    preset = "low" if total_gb and total_gb < 8 else ("medium" if total_gb and total_gb < 16 else "high")
    return {
        "os": platform.system(),
        "os_version": platform.version(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "cpu": cpu_name,
        "cores": cores,
        "ram_gb": total_gb,
        "total_ram_gb": total_gb,
        "recommended_ram_gb": rec,
        "preset": preset,
    }


def _mc_version_supported(version: str, show_snapshots: bool) -> bool:
    if not version:
        return False
    if not show_snapshots and not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
        return False
    return is_at_least(version, MIN_VERSION)


def get_all_versions(show_snapshots: bool = False, loader: str = "Vanilla") -> dict[str, Any]:
    manifest = _json_get("https://launchermeta.mojang.com/mc/game/version_manifest_v2.json", 20)
    latest = manifest.get("latest", {}).get("release", "")
    versions: list[str] = []
    for item in manifest.get("versions", []):
        vid = str(item.get("id") or "")
        vtype = str(item.get("type") or "")
        if vtype == "release":
            if _mc_version_supported(vid, False):
                versions.append(vid)
        elif show_snapshots and vtype in ("snapshot", "old_beta", "old_alpha"):
            if is_at_least(vid, MIN_VERSION):
                versions.append(vid)
    if loader == "Fabric":
        supported = set(get_fabric_supported())
        if supported:
            versions = [v for v in versions if v in supported]
    elif loader == "Quilt":
        supported = set(get_quilt_supported())
        if supported:
            versions = [v for v in versions if v in supported]
    elif loader == "Forge":
        supported = set(get_forge_minecraft_versions())
        if supported:
            versions = [v for v in versions if v in supported]
    elif loader == "NeoForge":
        versions = []
    return {"ok": True, "latest": latest, "versions": versions, "loader": loader}


def get_fabric_supported() -> list[str]:
    try:
        data = _json_get("https://meta.fabricmc.net/v2/versions/game", 20)
        out = []
        for item in data:
            v = str(item.get("version") or "")
            if item.get("stable") and is_at_least(v, MIN_VERSION):
                out.append(v)
        return out
    except Exception:
        return []


def get_quilt_supported() -> list[str]:
    try:
        data = _json_get("https://meta.quiltmc.org/v3/versions/game", 20)
        out = []
        for item in data:
            v = str(item.get("version") or "")
            if item.get("stable") and is_at_least(v, MIN_VERSION):
                out.append(v)
        return out
    except Exception:
        return []


def get_forge_minecraft_versions() -> list[str]:
    try:
        data = _json_get("https://files.minecraftforge.net/net/minecraftforge/forge/maven-metadata.json", 20)
        out = []
        for v in data.keys():
            if is_at_least(v, MIN_VERSION):
                out.append(v)
        # sort desc by version tuple
        out.sort(key=parse_version_tuple, reverse=True)
        return out
    except Exception:
        return []


def latest_forge_version(mc_version: str) -> str | None:
    try:
        data = _json_get("https://files.minecraftforge.net/net/minecraftforge/forge/maven-metadata.json", 20)
        versions = data.get(mc_version) or []
        if not versions:
            return None
        # last is usually latest
        return str(versions[-1])
    except Exception:
        return None


def versions_dir(mc_dir: str | os.PathLike[str]) -> Path:
    return Path(mc_dir) / "versions"


def is_vanilla_installed(mc_dir: str, version: str) -> bool:
    vdir = versions_dir(mc_dir) / version
    return (vdir / f"{version}.json").is_file() and ((vdir / f"{version}.jar").is_file() or (vdir / f"{version}.json").is_file())


def find_loader_version(mc_dir: str, prefix: str, mc_version: str) -> str | None:
    vdir = versions_dir(mc_dir)
    if not vdir.is_dir():
        return None
    candidates = []
    for child in vdir.iterdir():
        if not child.is_dir():
            continue
        name = child.name
        if not name.startswith(prefix):
            continue
        if mc_version and not name.endswith(mc_version):
            continue
        if (child / f"{name}.json").is_file():
            candidates.append(name)
    if not candidates:
        return None
    candidates.sort()
    return candidates[-1]


def is_profile_installed(mc_dir: str, version: str, loader: str) -> bool:
    if loader == "Vanilla":
        return is_vanilla_installed(mc_dir, version)
    if loader == "Fabric":
        return bool(find_loader_version(mc_dir, "fabric-loader-", version))
    if loader == "Quilt":
        return bool(find_loader_version(mc_dir, "quilt-loader-", version))
    if loader == "Forge":
        forge_id = latest_forge_version(version)
        if forge_id:
            name = f"{version}-forge-{forge_id}"
            vdir = versions_dir(mc_dir) / name
            if (vdir / f"{name}.json").is_file():
                return True
        vdir = versions_dir(mc_dir)
        if vdir.is_dir():
            for child in vdir.iterdir():
                if child.is_dir() and child.name.startswith(version + "-forge-") and (child / f"{child.name}.json").is_file():
                    return True
        return False
    return False

def get_installed_versions(mc_dir: str) -> list[str]:
    vdir = versions_dir(mc_dir)
    if not vdir.is_dir():
        return []
    out = []
    for child in vdir.iterdir():
        if child.is_dir() and (child / f"{child.name}.json").is_file():
            out.append(child.name)
    out.sort()
    return out


def read_version_java_component(mc_dir: str, version: str) -> str | None:
    path = versions_dir(mc_dir) / version / f"{version}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        comp = data.get("javaVersion", {}).get("component")
        return str(comp) if comp else None
    except Exception:
        return None


def required_java_major(version: str) -> int:
    vt = parse_version_tuple(version)
    if vt >= (1, 20, 5):
        return 21
    if vt >= (1, 17,):
        return 17
    return 8


def _java_major(java_path: str) -> int | None:
    try:
        proc = subprocess.run([java_path, "-version"], capture_output=True, text=True, timeout=10)
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        m = re.search(r'version "([0-9]+)(?:\.([0-9]+))?', text)
        if not m:
            return None
        major = int(m.group(1))
        if major == 1:
            return int(m.group(2) or 0)
        return major
    except Exception:
        return None


def _runtime_java(mc_dir: str, component: str | None = None) -> str | None:
    root = Path(mc_dir) / "runtime"
    if not root.is_dir():
        return None
    candidates = []
    if component:
        candidates.append(root / component)
    for child in root.iterdir():
        if child.is_dir():
            candidates.append(child)
    seen = set()
    for base in candidates:
        try:
            key = str(base.resolve()).lower()
        except Exception:
            key = str(base).lower()
        if key in seen:
            continue
        seen.add(key)
        for exe in base.rglob("javaw.exe" if os.name == "nt" else "java"):
            return str(exe)
        for exe in base.rglob("java.exe" if os.name == "nt" else "java"):
            return str(exe)
    return None


def _system_java() -> str | None:
    for name in ("javaw.exe", "java.exe", "java") if os.name == "nt" else ("java",):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        home = os.environ.get("ProgramFiles", r"C:\Program Files")
        roots = [Path(home) / "Java", Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Java"]
        for root in roots:
            if root.is_dir():
                for child in sorted(root.iterdir(), reverse=True):
                    for exe in (child / "bin" / "javaw.exe", child / "bin" / "java.exe"):
                        if exe.is_file():
                            return str(exe)
    return None


def find_java(java_path: str = "", mc_dir: str = "") -> str | None:
    custom = expand_path(java_path)
    if custom and Path(custom).is_file():
        if os.name == "nt" and custom.lower().endswith("java.exe"):
            w = custom[:-8] + "javaw.exe"
            if Path(w).is_file():
                return w
        return custom
    comp = None
    # try to infer component from installed versions not needed here
    runtime = _runtime_java(mc_dir, comp)
    if runtime:
        return runtime
    return _system_java()


def resolve_java(mc_dir: str, custom_java: str, version: str, launch_id: str | None = None) -> str:
    wanted = required_java_major(version)
    comp = read_version_java_component(mc_dir, launch_id or version)
    candidates = []
    custom = expand_path(custom_java)
    if custom:
        candidates.append(custom)
    runtime = _runtime_java(mc_dir, comp)
    if runtime:
        candidates.append(runtime)
    system = _system_java()
    if system:
        candidates.append(system)
    seen = set()
    for cand in candidates:
        if not cand:
            continue
        key = os.path.normcase(os.path.normpath(cand))
        if key in seen:
            continue
        seen.add(key)
        if not Path(cand).is_file():
            continue
        major = _java_major(cand)
        if major is None or major >= wanted:
            if os.name == "nt" and cand.lower().endswith("java.exe"):
                w = cand[:-8] + "javaw.exe"
                if Path(w).is_file():
                    return w
            return cand
    raise JavaMissingError(f"Не найдена подходящая Java (нужна Java {wanted}+). Укажи путь к javaw.exe в настройках.")


def ensure_installed(
    version: str,
    loader: str,
    mc_dir: str,
    java_path: str = "",
    callback: dict[str, Callable[..., None]] | None = None,
    status: Callable[[str, float | None], None] | None = None,
) -> dict[str, Any]:
    mc_path = Path(mc_dir)
    mc_path.mkdir(parents=True, exist_ok=True)

    def report(text: str, progress: float | None = None) -> None:
        if status:
            try:
                status(text, progress)
            except TypeError:
                status(text, progress)

    vanilla_fresh = False
    if is_vanilla_installed(mc_dir, version):
        report(f"Minecraft {version} уже установлен — загрузка не требуется.", 70)
    else:
        report(f"Установка Minecraft {version}...", 4)
        try:
            mll.install.install_minecraft_version(version, str(mc_path), callback=callback or {})
        except Exception as exc:
            raise LaunchError(f"Не удалось установить Minecraft {version}: {exc}") from exc
        vanilla_fresh = True

    loader_fresh = False
    launch_version = version
    loader_version = ""

    if loader == "Vanilla":
        return {"launch_version": launch_version, "vanilla_fresh": vanilla_fresh, "loader_fresh": False, "loader_version": ""}

    if loader == "Fabric":
        existing = find_loader_version(mc_dir, "fabric-loader-", version)
        if existing:
            report("Fabric уже установлен — установка не требуется.", 72)
            launch_version = existing
        else:
            if not mll.fabric.is_minecraft_version_supported(version):
                raise LaunchError(f"Fabric не поддерживает Minecraft {version}.")
            report("Определение Java для установки Fabric...", 74)
            java = resolve_java(mc_dir, java_path, version)
            report(f"Установка Fabric для Minecraft {version}...", 76)
            try:
                mll.fabric.install_fabric(version, str(mc_path), callback=callback or {}, java=java)
            except Exception as exc:
                raise LaunchError(f"Не удалось установить Fabric: {exc}") from exc
            launch_version = find_loader_version(mc_dir, "fabric-loader-", version) or version
            loader_fresh = True
        m = re.search(r"fabric-loader-([^-]+)-", launch_version)
        loader_version = m.group(1) if m else ""

    elif loader == "Quilt":
        existing = find_loader_version(mc_dir, "quilt-loader-", version)
        if existing:
            report("Quilt уже установлен — установка не требуется.", 72)
            launch_version = existing
        else:
            if not mll.quilt.is_minecraft_version_supported(version):
                raise LaunchError(f"Quilt не поддерживает Minecraft {version}.")
            report("Определение Java для установки Quilt...", 74)
            java = resolve_java(mc_dir, java_path, version)
            report(f"Установка Quilt для Minecraft {version}...", 76)
            try:
                mll.quilt.install_quilt(version, str(mc_path), callback=callback or {}, java=java)
            except Exception as exc:
                raise LaunchError(f"Не удалось установить Quilt: {exc}") from exc
            launch_version = find_loader_version(mc_dir, "quilt-loader-", version) or version
            loader_fresh = True
        m = re.search(r"quilt-loader-([^-]+)-", launch_version)
        loader_version = m.group(1) if m else ""

    elif loader == "Forge":
        forge_id = latest_forge_version(version)
        if not forge_id:
            raise LaunchError(f"Forge не найден для Minecraft {version}.")
        launch_version = f"{version}-forge-{forge_id}"
        vjson = versions_dir(mc_dir) / launch_version / f"{launch_version}.json"
        if vjson.is_file():
            report("Forge уже установлен — установка не требуется.", 72)
        else:
            report("Определение Java для установки Forge...", 74)
            java = resolve_java(mc_dir, java_path, version)
            report(f"Установка Forge {forge_id} для Minecraft {version}...", 76)
            try:
                mll.forge.install_forge_version(f"{version}-{forge_id}", str(mc_path), callback=callback or {}, java=java)
            except Exception as exc:
                raise LaunchError(f"Не удалось установить Forge: {exc}") from exc
            # some installs create different folder name
            if not (versions_dir(mc_dir) / launch_version / f"{launch_version}.json").is_file():
                found = find_loader_version(mc_dir, f"{version}-forge-", "")
                if found:
                    launch_version = found
            loader_fresh = True
        loader_version = forge_id

    elif loader == "NeoForge":
        raise LaunchError("NeoForge пока не поддерживается автоматически в этой версии лаунчера.")

    return {"launch_version": launch_version, "vanilla_fresh": vanilla_fresh, "loader_fresh": loader_fresh, "loader_version": loader_version}


def _split_server(server: str) -> tuple[str, str]:
    server = str(server or "").strip()
    if not server:
        return "", "25565"
    if ":" in server:
        host, port = server.rsplit(":", 1)
        if host and port.isdigit():
            return host, port
    return server, "25565"


def start_game(settings: dict[str, Any], launch_version: str, java_path: str) -> subprocess.Popen:
    mc_dir = settings["minecraft_directory"]
    username = settings["username"]
    ram_gb = int(settings["ram_gb"])
    jvm_args = [arg for arg in str(settings.get("jvm_args") or "").split() if arg]
    options: dict[str, Any] = {
        "username": username,
        "uuid": str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{username}")),
        "token": "",
        "jvmArguments": [f"-Xmx{ram_gb}G", f"-Xms{min(ram_gb, 2)}G"] + jvm_args,
        "launcherName": APP_NAME,
        "launcherVersion": APP_VERSION,
        "gameDirectory": mc_dir,
        "executablePath": java_path,
    }
    server, port = _split_server(str(settings.get("server") or ""))
    if server:
        options["server"] = server
        options["port"] = port
    try:
        command = mll.command.get_minecraft_command(launch_version, mc_dir, options)
    except Exception as exc:
        raise LaunchError(f"Не удалось собрать команду запуска для {launch_version}: {exc}") from exc
    creationflags = 0
    startupinfo = None
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        except Exception:
            startupinfo = None
    try:
        return subprocess.Popen(command, cwd=mc_dir, creationflags=creationflags, startupinfo=startupinfo)
    except FileNotFoundError as exc:
        raise JavaMissingError(f"Не удалось запустить Java ({java_path}). Укажи путь к javaw.exe в настройках.") from exc
    except OSError as exc:
        raise LaunchError(f"Не удалось запустить Minecraft: {exc}") from exc

OPTIMIZATION_MODS: dict[str, str] = {
    "sodium": "Sodium",
    "lithium": "Lithium",
    "ferrite-core": "FerriteCore",
    "entityculling": "Entity Culling",
    "immediatelyfast": "ImmediatelyFast",
    "modmenu": "Mod Menu",
    "fabric-api": "Fabric API",
    "moreculling": "More Culling",
    "badoptimizations": "BadOptimizations",
    "noisium": "Noisium",
    "debugify": "Debugify",
    "dynamic-fps": "Dynamic FPS",
}

PRESET_MODS: dict[str, list[str]] = {
    "low": ["sodium", "lithium", "ferrite-core", "fabric-api"],
    "medium": ["sodium", "lithium", "ferrite-core", "entityculling", "immediatelyfast", "modmenu", "fabric-api"],
    "high": [
        "sodium", "lithium", "ferrite-core", "entityculling", "immediatelyfast", "modmenu", "fabric-api",
        "moreculling", "badoptimizations", "noisium", "debugify", "dynamic-fps",
    ],
}
PRESET_MODS["recommended"] = PRESET_MODS["medium"]
PRESET_MODS["minimal"] = PRESET_MODS["low"]
PRESET_MODS["full"] = PRESET_MODS["high"]
PRESET_TITLES = {
    "low": "Лёгкий — Sodium, Lithium, FerriteCore, Fabric API",
    "medium": "Сбалансированный — 7 модов",
    "high": "Мощный — 12 модов, максимум производительности",
}


def _mods_manifest_path(mc_dir: str) -> Path:
    return Path(mc_dir) / "mods" / ".veloce_mods.json"


def _load_mods_manifest(mc_dir: str) -> dict[str, Any]:
    path = _mods_manifest_path(mc_dir)
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"items": {}}


def _save_mods_manifest(mc_dir: str, data: dict[str, Any]) -> None:
    path = _mods_manifest_path(mc_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _manifest_items(mc_dir: str) -> dict[str, dict[str, Any]]:
    data = _load_mods_manifest(mc_dir)
    items = data.get("items")
    return items if isinstance(items, dict) else {}


def _record_mod_install(mc_dir: str, info: dict[str, Any]) -> None:
    data = _load_mods_manifest(mc_dir)
    items = data.get("items")
    if not isinstance(items, dict):
        items = {}
    key = str(info.get("slug") or info.get("project_id") or info.get("filename") or "").lower().strip()
    if not key:
        return
    items[key] = {**items.get(key, {}), **info, "installed_at": int(time.time())}
    data["items"] = items
    _save_mods_manifest(mc_dir, data)


def get_installed_mod_keys(mc_dir: str) -> set[str]:
    keys: set[str] = set()
    for key, item in _manifest_items(mc_dir).items():
        if not isinstance(item, dict):
            continue
        for k in (key, item.get("slug"), item.get("project_id"), item.get("filename")):
            if k:
                keys.add(str(k).lower().strip())
    mods_dir = Path(mc_dir) / "mods"
    if mods_dir.is_dir():
        for p in mods_dir.iterdir():
            if p.is_file() and p.suffix.lower() in (".jar", ".jar.disabled", ".zip"):
                keys.add(p.name.lower())
    return keys


def _project_info(project_id: str) -> dict[str, Any] | None:
    try:
        data = _json_get(f"https://api.modrinth.com/v2/project/{urllib.parse.quote(project_id, safe='')}", timeout=15)
        if isinstance(data, dict):
            return data
    except Exception:
        return None
    return None


def _version_info(version_id: str) -> dict[str, Any] | None:
    try:
        data = _json_get(f"https://api.modrinth.com/v2/version/{urllib.parse.quote(version_id, safe='')}", timeout=15)
        if isinstance(data, dict):
            return data
    except Exception:
        return None
    return None


def search_modrinth_mods(query: str = "", mc_version: str = "", loader: str = "", limit: int = 30, offset: int = 0, mc_dir: str = "") -> dict[str, Any]:
    facets = [["project_type:mod"]]
    if mc_version:
        facets.append([f"versions:{mc_version}"])
    loader_name = (loader or "").strip().lower()
    if loader_name and loader_name not in ("vanilla", ""):
        facets.append([f"categories:{loader_name}"])
    params = {
        "limit": str(max(1, min(int(limit or 30), 100))),
        "offset": str(max(0, int(offset or 0))),
        "facets": json.dumps(facets),
        "index": "relevance" if (query or "").strip() else "downloads",
    }
    if (query or "").strip():
        params["query"] = query.strip()
    data = _json_get("https://api.modrinth.com/v2/search?" + urllib.parse.urlencode(params), timeout=20)
    hits = data.get("hits") or []
    installed_keys = get_installed_mod_keys(mc_dir) if mc_dir else set()
    items = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        slug = str(hit.get("slug") or hit.get("project_id") or "")
        project_id = str(hit.get("project_id") or "")
        is_installed = slug.lower() in installed_keys or project_id.lower() in installed_keys
        items.append({
            "slug": slug,
            "project_id": project_id,
            "title": hit.get("title") or hit.get("slug") or "Мод",
            "description": hit.get("description") or "",
            "icon_url": hit.get("icon_url") or "",
            "downloads": hit.get("downloads") or 0,
            "follows": hit.get("follows") or 0,
            "author": hit.get("author") or "",
            "categories": hit.get("categories") or [],
            "versions": hit.get("versions") or [],
            "source": "modrinth",
            "page_url": f"https://modrinth.com/mod/{slug or project_id}",
            "installed": is_installed,
        })
    return {
        "ok": True,
        "items": items,
        "total": int(data.get("total_hits") or 0),
        "offset": int(params["offset"]),
        "limit": int(params["limit"]),
        "source": "modrinth",
    }


def fetch_modrinth_version_raw(slug: str, mc_version: str, loader: str) -> dict[str, Any] | None:
    params = {"game_versions": json.dumps([mc_version]), "loaders": json.dumps([loader])}
    url = f"https://api.modrinth.com/v2/project/{slug}/version?{urllib.parse.urlencode(params)}"
    versions = _json_get(url, timeout=20)
    if not isinstance(versions, list) or not versions:
        return None
    version = versions[0]
    return version if isinstance(version, dict) else None


def _modrinth_file_from_version(version: dict[str, Any]) -> dict[str, Any] | None:
    files = version.get("files") or []
    file_info = None
    for item in files:
        if isinstance(item, dict) and item.get("primary"):
            file_info = item
            break
    if file_info is None and files and isinstance(files[0], dict):
        file_info = files[0]
    if not isinstance(file_info, dict) or not file_info.get("url"):
        return None
    return {
        "url": file_info.get("url"),
        "filename": file_info.get("filename") or "mod.jar",
        "size": int(file_info.get("size") or 0),
        "hashes": file_info.get("hashes") or {},
        "version_number": version.get("version_number") or version.get("name") or "",
        "version_id": version.get("id") or "",
        "dependencies": version.get("dependencies") or [],
        "project_id": version.get("project_id") or "",
    }


def resolve_mod_dependencies(slug: str, mc_version: str, loader: str, mc_dir: str) -> dict[str, Any]:
    version = fetch_modrinth_version_raw(slug, mc_version, loader)
    if not version:
        return {"ok": True, "dependencies": [], "missing": [], "version": None}
    file_info = _modrinth_file_from_version(version) or {}
    deps = version.get("dependencies") or []
    installed = get_installed_mod_keys(mc_dir)
    missing: list[dict[str, Any]] = []
    seen: set[str] = set()
    for dep in deps:
        if not isinstance(dep, dict):
            continue
        if str(dep.get("dependency_type") or "") != "required":
            continue
        project_id = str(dep.get("project_id") or "").strip()
        version_id = str(dep.get("version_id") or "").strip()
        dep_key = (project_id or version_id).lower()
        if not dep_key or dep_key in seen:
            continue
        seen.add(dep_key)
        # if dependency version is pinned, we can install that specific version; else install by project for mc_version/loader
        dep_slug = project_id
        dep_title = project_id
        dep_page = ""
        if project_id:
            info = _project_info(project_id)
            if isinstance(info, dict):
                dep_slug = str(info.get("slug") or project_id)
                dep_title = str(info.get("title") or dep_slug)
                dep_page = f"https://modrinth.com/mod/{dep_slug}"
        # installed?
        if dep_slug.lower() in installed or project_id.lower() in installed:
            continue
        missing.append({
            "project_id": project_id,
            "slug": dep_slug,
            "title": dep_title,
            "version_id": version_id,
            "page_url": dep_page or (f"https://modrinth.com/mod/{dep_slug}" if dep_slug else ""),
            "required": True,
        })
    return {"ok": True, "dependencies": deps, "missing": missing, "version": file_info}


def fetch_modrinth_version(slug: str, mc_version: str, loader: str) -> dict[str, Any] | None:
    try:
        params = {
            "loaders": json.dumps([loader.lower()]),
            "game_versions": json.dumps([mc_version]),
        }
        url = f"https://api.modrinth.com/v2/project/{slug}/version?{urllib.parse.urlencode(params)}"
        data = _json_get(url, 20)
        if not isinstance(data, list) or not data:
            return None
        for item in data:
            files = item.get("files") or []
            primary = None
            for f in files:
                if f.get("primary"):
                    primary = f
                    break
            if primary is None and files:
                primary = files[0]
            if not primary:
                continue
            return {
                "filename": str(primary.get("filename") or f"{slug}.jar"),
                "url": str(primary.get("url") or ""),
                "version": str(item.get("version_number") or ""),
                "size": int(primary.get("size") or 0),
                "hashes": primary.get("hashes") if isinstance(primary.get("hashes"), dict) else {},
            }
        return None
    except Exception:
        return None


def download_optimization_mods(
    mc_dir: str,
    mc_version: str,
    mods: list[str],
    status_cb: Callable[[str, int | None, str | None], None] | None = None,
    fabric_version: str = "",
) -> dict[str, Any]:
    mods_dir = Path(mc_dir) / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    index_path = Path(mc_dir) / "veloce-mods.json"
    index: dict[str, Any] = {"mods": {}, "fabric": {}}
    if index_path.is_file():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(loaded, dict):
                index = loaded
        except Exception:
            pass
    mods_index = index.get("mods") if isinstance(index.get("mods"), dict) else {}
    installed: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []
    total = max(1, len(mods))

    def report(text: str, percent: int | None, log: str | None = None) -> None:
        if not status_cb:
            return
        try:
            status_cb(text, percent, log)
        except TypeError:
            try:
                status_cb(text, percent)
            except TypeError:
                status_cb(text)

    for i, slug in enumerate(mods, start=1):
        label = OPTIMIZATION_MODS.get(slug, slug)
        base = 58 + int((i - 1) / total * 38)
        report(f"Мод {i}/{total}: {label}", base, f"Проверка {label}")
        try:
            info = fetch_modrinth_version(slug, mc_version, "fabric")
            if not info or not info.get("url"):
                failed.append(f"{label}: не найдена совместимая версия для {mc_version}")
                continue
            dest = mods_dir / info["filename"]
            expected = int(info.get("size") or 0)
            existing_path = None
            old = mods_index.get(slug)
            if isinstance(old, dict):
                old_name = str(old.get("filename") or "")
                if old_name and old_name != info["filename"]:
                    p = mods_dir / old_name
                    if p.is_file():
                        existing_path = p
            # Skip only when the exact file is present and its size matches the expected one.
            if dest.is_file() and dest.stat().st_size > 1024:
                if not expected or dest.stat().st_size == expected:
                    if existing_path and existing_path.is_file():
                        try:
                            existing_path.unlink()
                        except OSError:
                            pass
                    mods_index[slug] = {
                        "filename": info["filename"], "title": label, "version": info["version"],
                        "game_version": mc_version, "size": expected,
                        "sha512": (info.get("hashes") or {}).get("sha512", ""), "installed_at": int(time.time()),
                    }
                    skipped.append(label)
                    continue
            report(f"Скачивание {label}...", base, info["filename"])

            def progress(done: int, size: int, _i: int = i) -> None:
                if size > 0:
                    pct = 58 + int(((_i - 1) + min(1.0, done / size)) / total * 38)
                    report(f"Скачивание {label}... {done // 1024} КБ", pct)

            _download_file(
                info["url"], dest, timeout=90, expected_size=expected or None,
                hashes=info.get("hashes") or {}, progress=progress,
            )
            if existing_path and existing_path.is_file() and existing_path != dest:
                try:
                    existing_path.unlink()
                except OSError:
                    pass
            mods_index[slug] = {
                "filename": info["filename"], "title": label, "version": info["version"],
                "game_version": mc_version, "size": expected,
                "sha512": (info.get("hashes") or {}).get("sha512", ""), "installed_at": int(time.time()),
            }
            installed.append(f"{label} {info['version']}".strip())
        except Exception as exc:
            failed.append(f"{label}: {exc}")

    index["mods"] = mods_index
    fabric_map = index.get("fabric") if isinstance(index.get("fabric"), dict) else {}
    if fabric_version:
        fabric_map[mc_version] = fabric_version
    index["fabric"] = fabric_map
    try:
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return {"installed": installed, "skipped": skipped, "failed": failed, "mods_dir": str(mods_dir)}


def _install_one_modrinth_version(slug: str, mc_version: str, loader: str, mc_dir: str, project_title: str = "", pinned_version_id: str = "") -> dict[str, Any]:
    loader_name = (loader or "Fabric").strip() or "Fabric"
    version = None
    if pinned_version_id:
        version = _version_info(pinned_version_id)
    if not version:
        version = fetch_modrinth_version_raw(slug, mc_version, loader_name.lower())
    if not version:
        return {"ok": False, "error": f"Не нашёл совместимую версию «{project_title or slug}» для Minecraft {mc_version} ({loader_name})."}
    file_info = _modrinth_file_from_version(version)
    if not file_info or not file_info.get("url"):
        return {"ok": False, "error": f"У мода «{project_title or slug}» нет файла для скачивания."}
    url = file_info["url"]
    filename = file_info.get("filename") or f"{slug}.jar"
    size = int(file_info.get("size") or 0)
    hashes = file_info.get("hashes") or {}
    mods_dir = Path(mc_dir) / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    target = mods_dir / filename
    try:
        _download_file(url, target, timeout=90, expected_size=size or None, hashes=hashes or {})
    except Exception as exc:
        if target.exists():
            try:
                target.unlink()
            except Exception:
                pass
        return {"ok": False, "error": f"Не удалось скачать {filename}: {exc}"}
    actual = target.stat().st_size if target.exists() else 0
    if size and actual != size:
        try:
            target.unlink()
        except Exception:
            pass
        return {"ok": False, "error": f"Файл {filename} повреждён (размер не совпал)."}
    _record_mod_install(mc_dir, {
        "slug": slug,
        "project_id": str(version.get("project_id") or ""),
        "title": project_title or slug,
        "filename": filename,
        "version": file_info.get("version_number") or "",
        "version_id": str(version.get("id") or ""),
        "loader": loader_name.lower(),
        "mc_version": mc_version,
    })
    return {"ok": True, "message": f"Мод установлен: {filename}", "filename": filename, "path": str(target), "version": file_info.get("version_number"), "slug": slug, "title": project_title or slug}


def install_modrinth_mod(slug: str, mc_version: str, loader: str, mc_dir: str, callback=None, install_deps: bool = False, project_title: str = "") -> dict[str, Any]:
    slug = (slug or "").strip()
    if not slug:
        return {"ok": False, "error": "Не указан мод."}
    loader_name = (loader or "Fabric").strip() or "Fabric"
    if loader_name.lower() == "vanilla":
        return {"ok": False, "error": "Для модов нужна сборка Fabric/Forge/Quilt. Vanilla моды не поддерживает."}

    dep_info = resolve_mod_dependencies(slug, mc_version, loader_name.lower(), mc_dir)
    missing = dep_info.get("missing") or []
    if missing and not install_deps:
        return {
            "ok": False,
            "needs_deps": True,
            "missing": missing,
            "error": "Нужны дополнительные моды.",
            "message": "Этому моду нужны зависимости.",
        }

    installed_deps: list[dict[str, Any]] = []
    dep_errors: list[str] = []
    if missing and install_deps:
        for dep in missing:
            dep_slug = str(dep.get("slug") or dep.get("project_id") or "").strip()
            if not dep_slug:
                continue
            res = _install_one_modrinth_version(dep_slug, mc_version, loader_name.lower(), mc_dir, project_title=str(dep.get("title") or dep_slug), pinned_version_id=str(dep.get("version_id") or ""))
            if res.get("ok"):
                installed_deps.append({"slug": dep_slug, "title": dep.get("title") or dep_slug, "filename": res.get("filename")})
            else:
                dep_errors.append(str(res.get("error") or dep_slug))

    result = _install_one_modrinth_version(slug, mc_version, loader_name.lower(), mc_dir, project_title=project_title or slug)
    if not result.get("ok"):
        if installed_deps:
            result["installed_deps"] = installed_deps
        if dep_errors:
            result["dep_errors"] = dep_errors
        return result

    result["installed_deps"] = installed_deps
    result["dep_errors"] = dep_errors
    if installed_deps:
        names = ", ".join([d.get("title") or d.get("slug") or "зависимость" for d in installed_deps[:4]])
        more = "" if len(installed_deps) <= 4 else f" и ещё {len(installed_deps) - 4}"
        result["message"] = f"Мод установлен: {result.get('filename')}. Также установлены зависимости: {names}{more}."
    if dep_errors:
        result["warning"] = "Некоторые зависимости не удалось установить: " + "; ".join(dep_errors[:3])
    return result


def list_mods(mc_dir: str) -> list[dict[str, Any]]:
    mods_dir = Path(mc_dir) / "mods"
    if not mods_dir.is_dir():
        return []
    manifest = _manifest_items(mc_dir)
    by_filename = {}
    for slug, info in manifest.items():
        if not isinstance(info, dict):
            continue
        fn = str(info.get("filename") or "").lower()
        if fn:
            by_filename[fn] = {**info, "slug": info.get("slug") or slug}
    items: list[dict[str, Any]] = []
    for path in mods_dir.iterdir():
        if not path.is_file():
            continue
        if path.name.lower() == ".veloce_mods.json":
            continue
        if path.suffix.lower() not in (".jar", ".zip", ".disabled"):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        meta = by_filename.get(path.name.lower(), {})
        items.append({
            "name": path.name,
            "filename": path.name,
            "size": stat.st_size,
            "mtime": int(stat.st_mtime),
            "title": meta.get("title") or "",
            "slug": meta.get("slug") or "",
            "project_id": meta.get("project_id") or "",
            "version": meta.get("version") or "",
        })
    items.sort(key=lambda item: (item.get("title") or item["name"]).lower())
    return items


def delete_mod(mc_dir: str, filename: str) -> dict[str, Any]:
    mods_dir = Path(mc_dir) / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    name = Path(str(filename or "")).name
    if not name or name in (".", ".."):
        return {"ok": False, "error": "Некорректное имя файла."}
    target = (mods_dir / name).resolve()
    if mods_dir.resolve() not in target.parents:
        return {"ok": False, "error": "Можно удалять только файлы из папки mods."}
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": "Файл мода не найден."}
    try:
        target.unlink()
    except Exception as e:
        return {"ok": False, "error": f"Не удалось удалить мод: {e}"}
    # remove from manifest
    data = _load_mods_manifest(mc_dir)
    items = data.get("items")
    if isinstance(items, dict):
        to_del = []
        for k, v in items.items():
            if isinstance(v, dict) and str(v.get("filename") or "").lower() == name.lower():
                to_del.append(k)
        for k in to_del:
            items.pop(k, None)
        data["items"] = items
        _save_mods_manifest(mc_dir, data)
    return {"ok": True, "message": f"Мод удалён: {name}", "filename": name}


def create_texture_pack(mc_dir: str, name: str, description: str = "") -> str:
    packs_dir = Path(mc_dir) / "resourcepacks"
    packs_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^\w\-. ]", "_", str(name or "").strip()).strip(" .") or "VelocePack"
    safe_name = safe_name[:48]
    description = str(description or "").strip() or "Текстур-пак Veloce Launcher"
    dest = packs_dir / f"{safe_name}.zip"
    meta = {"pack": {"pack_format": 46, "description": description}}
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("pack.mcmeta", json.dumps(meta, ensure_ascii=False, indent=2))
        icon = resource_path("assets", "icon_64.png")
        if not icon.is_file():
            icon = resource_path("assets", "icon.png")
        if icon.is_file():
            archive.write(icon, "pack.png")
        archive.writestr("assets/minecraft/textures/veloce_pack.txt", "Created by Veloce Launcher")
    return str(dest)


def open_folder(path: str | os.PathLike[str]) -> None:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(target))
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:
        raise LaunchError(f"Не удалось открыть папку {target}: {exc}") from exc
