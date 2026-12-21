from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import webbrowser
from collections import deque
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import webview

from veloce import APP_NAME, APP_VERSION
from veloce import minecraft as mc
from veloce import store
from veloce.paths import get_base_dir, get_default_minecraft_dir, resource_path
from veloce.tunnel import LanNetworkManager, detect_lan_port

VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?([-.+][A-Za-z0-9_.-]+)?$")
NICK_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")

BACKGROUNDS = [
    {"name": "bg_forest.jpg", "title": "Лес"},
    {"name": "bg_cherry.jpg", "title": "Сакура"},
    {"name": "bg_night.jpg", "title": "Ночь"},
    {"name": "bg_day.jpg", "title": "Свет"},
    {"name": "bg_cave.jpg", "title": "Пещера"},
    {"name": "bg_nether.jpg", "title": "Незер"},
    {"name": "bg_end.jpg", "title": "Край"},
    {"name": "bg_ocean.jpg", "title": "Океан"},
    {"name": "bg_village.jpg", "title": "Деревня"},
]
BUILD_LOADERS = [
    {"value": "Vanilla", "label": "Vanilla", "supported": True},
    {"value": "Fabric", "label": "Fabric", "supported": True},
    {"value": "Forge", "label": "Forge", "supported": True},
    {"value": "Quilt", "label": "Quilt", "supported": True},
    {"value": "NeoForge", "label": "NeoForge (скоро)", "supported": False},
]
_LOADER_LABELS = {"Vanilla": "Vanilla", "Fabric": "Fabric", "Forge": "Forge", "Quilt": "Quilt", "NeoForge": "NeoForge"}
_STATUS_MAP = {
    "Download Libraries": "Загрузка библиотек...",
    "Download Client Jar": "Загрузка клиента...",
    "Download Assets": "Загрузка ресурсов...",
    "Extract Natives": "Распаковка библиотек...",
    "Install Libraries": "Установка библиотек...",
    "Running forge installer": "Запуск установщика Forge...",
    "Running fabric installer": "Запуск установщика Fabric...",
    "Running quilt installer": "Запуск установщика Quilt...",
    "Running installer": "Запуск установщика...",
}
_SAVE_KEYS = (
    "username", "ram_gb", "version", "loader", "minecraft_directory", "java_path",
    "jvm_args", "close_on_launch", "show_snapshots", "background", "accent",
    "tunnel_port", "tunnel_mode", "tunnel_host",
)


def _loader_label(loader: Any) -> str:
    name = str(loader or "Vanilla").strip()
    return _LOADER_LABELS.get(name, name or "Vanilla")


def _normalize_version(value: Any) -> str:
    version = str(value or "").strip()
    return version if VERSION_RE.match(version) else ""


def install_status_text(status: dict[str, Any]) -> str:
    status_text = str(status.get("status") or "").strip()
    file_name = str(status.get("file") or "").strip()
    if status_text in _STATUS_MAP:
        return _STATUS_MAP[status_text]
    if status_text.lower().startswith("download "):
        return f"Загрузка: {status_text[9:].strip() or 'файлов'}..."
    if status_text.lower().startswith("install "):
        return f"Установка: {status_text[8:].strip() or 'компонентов'}..."
    if status_text:
        return f"{status_text}: {file_name}" if file_name else status_text
    if file_name:
        return f"Загрузка: {file_name}"
    return "Подготовка..."


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return


class Api:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._window: webview.Window | None = None
        self._busy = False
        self._operation: threading.Thread | None = None
        self._running_process: subprocess.Popen[Any] | None = None
        self._log_lines: deque[str] = deque(maxlen=350)
        self._loader_cache: dict[str, dict[str, Any]] = {}
        self._tunnel = LanNetworkManager()

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    # ------------------------------------------------------------------ events
    def _emit(self, event: str, payload: dict[str, Any]) -> None:
        window = self._window
        if window is None:
            return
        data = json.dumps(payload, ensure_ascii=False)
        script = f"window.__veloce_emit && window.__veloce_emit({json.dumps(event)}, {data});"
        try:
            window.evaluate_js(script)
        except Exception:
            pass

    def _status(self, text: str, percent: int | None = None, log: str | None = None) -> None:
        with self._lock:
            if log:
                stamp = time.strftime("%H:%M:%S")
                self._log_lines.append(f"[{stamp}] {log}")
        payload: dict[str, Any] = {"text": text}
        if percent is not None:
            payload["percent"] = max(0, min(100, int(percent)))
        self._emit("status", payload)

    def _try_busy(self, message: str) -> bool:
        with self._lock:
            if self._busy:
                return False
            self._busy = True
        self._emit("busy", {"busy": True, "message": message})
        return True

    def _release_busy(self) -> None:
        with self._lock:
            self._busy = False
        self._emit("busy", {"busy": False})

    def _error(self, message: str) -> None:
        self._emit("error", {"message": message})

    def _make_callback(self, start: int, span: int, prefix: str = ""):
        state = {"last": -1, "text": "", "max": 0}

        def set_status(text: str) -> None:
            text = install_status_text({"status": text})
            if prefix:
                text = f"{prefix}{text}"
            if text != state["text"]:
                state["text"] = text
                self._status(text, state["last"] if state["last"] >= 0 else start, text)

        def set_max(maximum: int) -> None:
            try:
                state["max"] = int(maximum or 0)
            except Exception:
                state["max"] = 0

        def set_progress(current: int) -> None:
            maximum = int(state.get("max") or 0)
            try:
                current_i = int(current or 0)
            except Exception:
                current_i = 0
            if maximum > 0:
                percent = start + int((current_i / maximum) * span)
                percent = max(start, min(start + span, percent))
            else:
                percent = start
            if percent != state["last"]:
                state["last"] = percent
                self._status(state.get("text") or "Загрузка...", percent)

        return {"setStatus": set_status, "setProgress": set_progress, "setMax": set_max}

    # ------------------------------------------------------------------ window
    def window_minimize(self) -> dict[str, Any]:
        try:
            if self._window:
                self._window.minimize()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def window_toggle_maximize(self) -> dict[str, Any]:
        try:
            if not self._window:
                return {"ok": False, "error": "Окно не готово."}
            try:
                self._window.toggle_fullscreen()
            except Exception:
                self._window.maximize()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def window_close(self) -> dict[str, Any]:
        return self._close_window()

    def _close_window(self) -> dict[str, Any]:
        try:
            with self._lock:
                proc = self._running_process
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            try:
                self._tunnel.stop()
            except Exception:
                pass
            if self._window:
                self._window.destroy()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ init / config
    def get_init(self) -> dict[str, Any]:
        try:
            store.init_db()
            cfg = store.load_config()
            builds = store.get_builds()
            active_id = store.get_active_build_id()
            active = store.get_build(active_id) if active_id else None
            if not active and builds:
                active = builds[0]
                active_id = str(active.get("id") or "")
            if active:
                cfg["version"] = active.get("version", cfg.get("version", ""))
                cfg["loader"] = active.get("loader", cfg.get("loader", "Vanilla"))
                cfg["ram_gb"] = active.get("ram_gb", cfg.get("ram_gb", 4))
            return {
                "ok": True,
                "config": cfg,
                "builds": builds,
                "activeId": active_id,
                "activeBuild": active,
                "appVersion": APP_VERSION,
                "appName": APP_NAME,
                "minecraftDir": get_default_minecraft_dir(),
                "backgrounds": BACKGROUNDS,
                "loaders": BUILD_LOADERS,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def save_config(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            data = dict(payload or {})
            if "username" in data:
                nick = str(data.get("username") or "").strip()
                if nick and not NICK_RE.fullmatch(nick):
                    return {"ok": False, "error": "Ник: 1–16 символов, только латиница, цифры и «_»."}
                data["username"] = nick
            cfg = store.load_config()
            for key in _SAVE_KEYS:
                if key in data and data[key] is not None:
                    cfg[key] = data[key]
            mc_dir = mc.expand_path(cfg.get("minecraft_directory"))
            if mc_dir:
                cfg["minecraft_directory"] = mc_dir
            java_path = mc.expand_path(cfg.get("java_path"))
            if java_path:
                cfg["java_path"] = java_path
            for key in ("tunnel_port", "tunnel_mode", "tunnel_host"):
                if key in data and data[key] is not None:
                    cfg[key] = data[key]
            cfg = store.save_config(cfg)
            # Active build mirrors version / loader / RAM.
            active_id = store.get_active_build_id()
            if active_id:
                fields: dict[str, Any] = {}
                if "version" in data:
                    fields["version"] = cfg["version"]
                if "loader" in data:
                    fields["loader"] = cfg["loader"]
                if "ram_gb" in data:
                    fields["ram_gb"] = cfg["ram_gb"]
                if fields:
                    store.update_build_fields(active_id, **fields)
            return {"ok": True, "config": cfg}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ builds
    def get_builds(self) -> dict[str, Any]:
        try:
            return {"ok": True, "items": store.get_builds(), "activeId": store.get_active_build_id()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def set_active_build(self, build_id: str) -> dict[str, Any]:
        try:
            build = store.get_build(build_id)
            if not build:
                return {"ok": False, "error": "Сборка не найдена."}
            store.set_active_build_id(build_id)
            cfg = store.load_config()
            cfg["version"] = build.get("version", cfg.get("version"))
            cfg["loader"] = build.get("loader", cfg.get("loader"))
            cfg["ram_gb"] = build.get("ram_gb", cfg.get("ram_gb"))
            cfg = store.save_config(cfg)
            return {"ok": True, "build": build, "config": cfg, "activeId": build.get("id")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def save_build(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            data = dict(payload or {})
            name = str(data.get("name") or "").strip()
            if not name:
                return {"ok": False, "error": "Введи название сборки."}
            version = _normalize_version(data.get("version"))
            if not version:
                return {"ok": False, "error": "Выбери версию Minecraft."}
            loader = _loader_label(data.get("loader"))
            if loader not in mc_all_loaders():
                return {"ok": False, "error": "Неизвестный загрузчик."}
            try:
                ram = int(data.get("ram_gb", 4))
            except Exception:
                ram = 4
            ram = max(2, min(32, ram))
            build_id = str(data.get("id") or "").strip() or f"b{int(time.time() * 1000):x}"
            existing = store.get_build(build_id) or {}
            record = {
                "id": build_id,
                "name": name[:48],
                "version": version,
                "loader": loader,
                "ram_gb": ram,
                "description": str(data.get("description") or "").strip()[:160],
                "cover": str(data.get("cover") or existing.get("cover") or "").strip(),
            }
            build = store.save_build_record(record)
            cfg = store.load_config()
            if str(store.get_active_build_id()) == str(build.get("id")):
                cfg["version"] = build["version"]
                cfg["loader"] = build["loader"]
                cfg["ram_gb"] = build["ram_gb"]
                cfg = store.save_config(cfg)
            return {
                "ok": True,
                "build": build,
                "items": store.get_builds(),
                "activeId": store.get_active_build_id(),
                "config": cfg,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def remove_build(self, build_id: str) -> dict[str, Any]:
        try:
            if not store.get_build(build_id):
                return {"ok": False, "error": "Сборка не найдена."}
            was_active = str(store.get_active_build_id()) == str(build_id)
            store.delete_build_record(build_id)
            active_id = store.get_active_build_id()
            active = store.get_build(active_id) if active_id else None
            cfg = store.load_config()
            if active and was_active:
                cfg["version"] = active.get("version", cfg.get("version"))
                cfg["loader"] = active.get("loader", cfg.get("loader"))
                cfg["ram_gb"] = active.get("ram_gb", cfg.get("ram_gb"))
                cfg = store.save_config(cfg)
            return {"ok": True, "items": store.get_builds(), "activeId": store.get_active_build_id(), "config": cfg}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_history(self, limit: int = 12) -> dict[str, Any]:
        try:
            return {"ok": True, "items": store.get_history(int(limit or 12))}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ system / versions / java
    def get_system_specs(self) -> dict[str, Any]:
        try:
            return {"ok": True, **mc.get_system_specs()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_versions(self, show_snapshots: bool = False, loader: str = "Vanilla") -> dict[str, Any]:
        loader_name = _loader_label(loader)
        cache_key = f"{'1' if show_snapshots else '0'}:{loader_name}"
        now = time.time()
        with self._lock:
            cached = self._loader_cache.get(cache_key)
            if cached and now - float(cached.get("ts", 0)) < 300:
                data = dict(cached.get("data") or {})
                data["cached"] = True
                return data
        try:
            data = mc.get_all_versions(show_snapshots=show_snapshots, loader=loader_name)
            data["ok"] = True
            data["cached"] = False
            with self._lock:
                self._loader_cache[cache_key] = {"ts": now, "data": data}
            return data
        except Exception as exc:
            return {"ok": False, "error": str(exc), "latest": "", "versions": []}

    def _resolve_mc_dir(self, value: Any = "") -> str:
        raw = mc.expand_path(value)
        if raw:
            return raw
        try:
            cfg = store.load_config()
            configured = mc.expand_path(cfg.get("minecraft_directory"))
            if configured:
                return configured
        except Exception:
            pass
        return get_default_minecraft_dir()

    def _normalize_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = store.load_config()
        username = str(payload.get("username") or cfg.get("username") or "").strip()
        if not username:
            raise mc.LaunchError("Укажи ник в игре на главном экране.")
        if not NICK_RE.fullmatch(username):
            raise mc.LaunchError("Ник: 1–16 символов, только латиница, цифры и «_».")
        version = str(payload.get("version") or cfg.get("version") or "").strip()
        if not version or version == "Загрузка...":
            raise mc.LaunchError("Выбери версию Minecraft в настройках сборки.")
        loader = _loader_label(payload.get("loader") or cfg.get("loader") or "Vanilla")
        try:
            ram_gb = int(payload.get("ram_gb", cfg.get("ram_gb", 4)))
        except Exception:
            ram_gb = 4
        ram_gb = max(2, min(32, ram_gb))
        mc_dir = self._resolve_mc_dir(payload.get("minecraft_directory") or cfg.get("minecraft_directory"))
        java_path = mc.expand_path(payload.get("java_path") or cfg.get("java_path"))
        jvm_args = str(payload.get("jvm_args") if payload.get("jvm_args") is not None else (cfg.get("jvm_args") or "")).strip()
        close_on_launch = bool(payload.get("close_on_launch", cfg.get("close_on_launch", False)))
        show_snapshots = bool(payload.get("show_snapshots", cfg.get("show_snapshots", False)))
        build_id = str(payload.get("build_id") or payload.get("buildId") or "").strip()
        server = str(payload.get("server") or "").strip()
        port = str(payload.get("port") or "").strip()
        normalized = {
            "username": username, "version": version, "loader": loader, "ram_gb": ram_gb,
            "minecraft_directory": mc_dir, "java_path": java_path, "jvm_args": jvm_args,
            "close_on_launch": close_on_launch, "show_snapshots": show_snapshots,
            "build_id": build_id, "server": server, "port": port,
        }
        save = dict(cfg)
        for key in ("username", "version", "loader", "ram_gb", "minecraft_directory", "java_path", "jvm_args", "close_on_launch", "show_snapshots"):
            save[key] = normalized[key]
        store.save_config(save)
        return normalized

    def detect_java(self, java_path: str = "", mc_dir: str = "", version: str = "") -> dict[str, Any]:
        try:
            resolved_dir = self._resolve_mc_dir(mc_dir)
            path = mc.find_java(java_path=java_path, mc_dir=resolved_dir)
            if not path:
                return {"ok": False, "code": "java_missing", "error": "Java не найдена автоматически."}
            source = "system"
            cfg_java = mc.expand_path(java_path)
            if cfg_java:
                try:
                    if Path(path).resolve() == Path(cfg_java).resolve():
                        source = "custom"
                except OSError:
                    if os.path.normcase(path) == os.path.normcase(cfg_java):
                        source = "custom"
            else:
                runtime_root = (Path(resolved_dir) / "runtime").resolve()
                try:
                    Path(path).resolve().relative_to(runtime_root)
                    source = "runtime"
                except Exception:
                    source = "system"
            major = mc._java_major(path)
            required = mc.required_java_major(version) if version else 0
            suitable = major is None or major >= required
            return {
                "ok": True, "path": path, "source": source, "label": os.path.basename(path),
                "major": major, "required": required, "suitable": suitable,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ install / launch
    def _install_task(self, settings: dict[str, Any], launch_after: bool) -> None:
        result: dict[str, Any] = {"ok": False}
        try:
            self._status("Подготовка к установке...", 2, "Старт установки")
            callback = self._make_callback(5, 75)
            info = mc.ensure_installed(
                version=settings["version"], loader=settings["loader"], mc_dir=settings["minecraft_directory"],
                java_path=settings["java_path"], callback=callback, status=self._status,
            )
            result.update(info)
            if launch_after:
                self._status("Запуск Minecraft...", 92, "Запуск процесса")
                launch_id = info.get("launch_version") or settings["version"]
                java_path = mc.resolve_java(settings["minecraft_directory"], settings["java_path"], settings["version"], launch_id=launch_id)
                proc = mc.start_game(settings, launch_id, java_path)
                with self._lock:
                    self._running_process = proc
                store.add_history(settings["username"], settings["version"], settings["loader"])
                result.update({"ok": True, "pid": proc.pid, "launch_version": launch_id})
                self._emit("launched", {"pid": proc.pid, "version": launch_id, "loader": settings["loader"], "id": settings.get("build_id") or ""})
                self._status("Minecraft запущен.", 100, f"PID {proc.pid}")
                if settings.get("close_on_launch"):
                    time.sleep(1.0)
                    self._close_window()
                    return
                self._watch_process(proc)
            else:
                parts = ["Minecraft " + settings["version"] + (" уже установлен" if not info.get("vanilla_fresh") else " установлен")]
                if settings["loader"] != "Vanilla":
                    parts.append(settings["loader"] + (" уже установлен" if not info.get("loader_fresh") else " установлен"))
                msg = "Готово: " + ", ".join(parts) + "."
                result.update({"ok": True, "message": msg})
                self._status(msg, 100, msg)
                self._emit("install_done", result)
        except mc.JavaMissingError as exc:
            message = str(exc)
            result = {"ok": False, "error": message, "code": "java_missing"}
            self._status(message, 0, message)
            self._error(message)
            self._emit("install_done", result)
        except Exception as exc:
            message = str(exc)
            result = {"ok": False, "error": message}
            self._status(message, 0, message)
            self._error(message)
            self._emit("install_done", result)
        finally:
            self._release_busy()

    def _watch_process(self, proc: subprocess.Popen[Any]) -> None:
        def worker() -> None:
            code = proc.wait()
            with self._lock:
                if self._running_process is proc:
                    self._running_process = None
            self._status(f"Игра закрыта (код {code}).", 100, f"Процесс завершился с кодом {code}")

        threading.Thread(target=worker, daemon=True, name="veloce-watch").start()

    def launch(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._try_busy("Запуск Minecraft..."):
            return {"ok": False, "error": "Уже выполняется другая операция. Дождись её завершения."}
        try:
            settings = self._normalize_settings(payload or {})
            threading.Thread(target=self._install_task, args=(settings, True), daemon=True, name="veloce-launch").start()
            return {"ok": True}
        except Exception as exc:
            self._release_busy()
            return {"ok": False, "error": str(exc)}

    def install_only(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._try_busy("Установка..."):
            return {"ok": False, "error": "Уже выполняется другая операция. Дождись её завершения."}
        try:
            settings = self._normalize_settings(payload or {})
            threading.Thread(target=self._install_task, args=(settings, False), daemon=True, name="veloce-install").start()
            return {"ok": True}
        except Exception as exc:
            self._release_busy()
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ optimization
    def _ensure_fabric_build(self, mc_dir: str, mc_version: str, callback=None, status=None, java_path: str = "") -> str:
        loader = "Fabric"
        if mc.is_profile_installed(mc_dir, mc_version, loader):
            return mc.find_loader_version(mc_dir, "fabric-loader-", mc_version) or ""
        install = mc.ensure_installed(
            version=mc_version, loader=loader, mc_dir=mc_dir, java_path=java_path, callback=callback, status=status,
        )
        return str(install.get("launch_version") or "")

    def install_optimization(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._try_busy("Установка оптимизации..."):
            return {"ok": False, "error": "Уже выполняется другая операция. Дождись её завершения."}
        payload = payload or {}
        try:
            cfg = store.load_config()
            version = _normalize_version(payload.get("version") or cfg.get("version"))
            if not version:
                raise mc.LaunchError("Выбери версию Minecraft.")
            loader = _loader_label(payload.get("loader") or cfg.get("loader") or "Vanilla")
            if loader != "Fabric" and not payload.get("confirm_fabric"):
                self._release_busy()
                return {
                    "ok": False,
                    "code": "fabric_required",
                    "error": f"Моды оптимизации работают на Fabric. Установить Fabric для Minecraft {version} и продолжить?",
                    "version": version,
                    "loader": loader,
                }
            mods = payload.get("mods")
            if not isinstance(mods, list) or not mods:
                preset = str(payload.get("preset") or "medium").strip().lower()
                mods = mc.PRESET_MODS.get(preset) or mc.PRESET_MODS["medium"]
            mods = [str(x) for x in mods]
            mc_dir = self._resolve_mc_dir(payload.get("mc_dir") or cfg.get("minecraft_directory"))
            java_path = mc.expand_path(payload.get("java_path") or cfg.get("java_path"))
            threading.Thread(
                target=self._optimization_task, args=(mc_dir, version, loader, mods, java_path), daemon=True, name="veloce-opt",
            ).start()
            return {"ok": True}
        except Exception as exc:
            self._release_busy()
            return {"ok": False, "error": str(exc)}

    def _optimization_task(self, mc_dir: str, version: str, loader: str, mods: list[str], java_path: str) -> None:
        try:
            self._status("Проверка Minecraft...", 4, "Проверка установки")
            callback = self._make_callback(10, 40, "Fabric: ")
            if loader != "Fabric":
                self._status("Оптимизация работает с Fabric. Устанавливаю Fabric...", 6, "Fabric required")
            fabric_version = self._ensure_fabric_build(mc_dir, version, callback=callback, status=self._status, java_path=java_path)
            self._status("Скачивание модов оптимизации...", 58, "Modrinth")
            result = mc.download_optimization_mods(mc_dir, version, mods, self._status, fabric_version=fabric_version)
            installed = result.get("installed") or []
            skipped = result.get("skipped") or []
            failed = result.get("failed") or []
            parts = []
            if installed:
                parts.append(f"Установлено: {len(installed)}")
            if skipped:
                parts.append(f"уже было: {len(skipped)}")
            if failed:
                parts.append(f"ошибок: {len(failed)}")
            message = "Оптимизация готова. " + ((", ".join(parts) + ".") if parts else "Нет изменений.")
            if loader != "Fabric":
                message += f" Fabric для {version} установлен — создай или выбери сборку с загрузчиком Fabric."
            if failed:
                message += " Не установились: " + "; ".join(failed[:4]) + "."
            self._status(message, 100, message)
            payload_done = {"ok": not failed, "message": message, "result": result}
            if failed:
                payload_done["error"] = message
            self._emit("optimization_done", payload_done)
        except Exception as exc:
            message = str(exc)
            self._status(message, 0, message)
            self._error(message)
            self._emit("optimization_done", {"ok": False, "error": message})
        finally:
            self._release_busy()

    # ------------------------------------------------------------------ servers / friends
    def get_servers(self) -> dict[str, Any]:
        try:
            return {"ok": True, "items": store.get_servers()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def add_server(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            payload = payload or {}
            store.add_server(
                str(payload.get("name", "")), str(payload.get("ip", "")),
                str(payload.get("version", "")), str(payload.get("tag", "")), str(payload.get("description", "")),
            )
            return {"ok": True, "items": store.get_servers()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def remove_server(self, server_id: int) -> dict[str, Any]:
        try:
            store.remove_server(int(server_id))
            return {"ok": True, "items": store.get_servers()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_friends(self) -> dict[str, Any]:
        try:
            return {"ok": True, "items": store.get_friends()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def add_friend(self, name: str) -> dict[str, Any]:
        try:
            store.add_friend(name)
            return {"ok": True, "items": store.get_friends()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def remove_friend(self, friend_id: int) -> dict[str, Any]:
        try:
            store.remove_friend(int(friend_id))
            return {"ok": True, "items": store.get_friends()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ content
    def get_content_state(self, mc_dir: str = "") -> dict[str, Any]:
        try:
            resolved = self._resolve_mc_dir(mc_dir)
            return {
                "ok": True, "mc_dir": resolved, "specs": mc.get_system_specs(),
                "mods": mc.list_mods(resolved), "java": self.detect_java(mc_dir=resolved),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def list_mods(self, mc_dir: str = "") -> dict[str, Any]:
        try:
            resolved = self._resolve_mc_dir(mc_dir)
            return {"ok": True, "items": mc.list_mods(resolved), "mc_dir": resolved}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def delete_mod(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            payload = payload or {}
            mc_dir = self._resolve_mc_dir(payload.get("mc_dir") or payload.get("minecraft_directory"))
            filename = str(payload.get("filename") or payload.get("name") or "").strip()
            if not filename:
                return {"ok": False, "error": "Не указано имя файла мода."}
            return mc.delete_mod(str(mc_dir), filename)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def create_texture_pack(self, mc_dir: str = "", name: str = "VelocePack", description: str = "") -> dict[str, Any]:
        try:
            resolved = self._resolve_mc_dir(mc_dir)
            path = mc.create_texture_pack(resolved, name, description)
            return {"ok": True, "path": path, "message": f"Текстур-пак создан: {os.path.basename(path)}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_mods_folder(self, mc_dir: str = "") -> dict[str, Any]:
        try:
            path = Path(self._resolve_mc_dir(mc_dir)) / "mods"
            mc.open_folder(path)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_resourcepacks_folder(self, mc_dir: str = "") -> dict[str, Any]:
        try:
            path = Path(self._resolve_mc_dir(mc_dir)) / "resourcepacks"
            mc.open_folder(path)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_game_folder(self, mc_dir: str = "") -> dict[str, Any]:
        try:
            path = Path(self._resolve_mc_dir(mc_dir))
            mc.open_folder(path)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ pickers
    def pick_java_file(self) -> dict[str, Any]:
        try:
            if not self._window:
                return {"ok": False, "error": "Окно не готово."}
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN, allow_multiple=False, file_types=("Java (javaw.exe;java.exe)", "All files (*.*)")
            )
            if not result:
                return {"ok": False, "cancelled": True}
            path = result[0] if isinstance(result, (list, tuple)) else str(result)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_mc_folder(self) -> dict[str, Any]:
        try:
            if not self._window:
                return {"ok": False, "error": "Окно не готово."}
            result = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            if not result:
                return {"ok": False, "cancelled": True}
            path = result[0] if isinstance(result, (list, tuple)) else str(result)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ tunnel
    def detect_lan_port(self) -> dict[str, Any]:
        try:
            cfg = store.load_config()
            lan = detect_lan_port(self._resolve_mc_dir(cfg.get("minecraft_directory")))
            return {"ok": True, "port": lan or 0}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "port": 0}

    def tunnel_start(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        port = payload.get("port") or payload.get("local_port") or 0
        mode = str(payload.get("mode") or "host")
        room = str(payload.get("room") or "")
        result = self._tunnel.start(port=port, mode=mode, room=room, callback=self._emit)
        if result.get("ok") and str(mode).lower() in ("host", "create", "server"):
            try:
                cfg = store.load_config()
                lan = detect_lan_port(self._resolve_mc_dir(cfg.get("minecraft_directory")))
                if lan and lan != int(port):
                    result["warning"] = (
                        f"В Minecraft открыт порт {lan}, а сеть создаётся для порта {port}. "
                        f"Проверь, что ввёл правильный порт из чата."
                    )
                    result["lan_port"] = lan
            except Exception:
                pass
        return result

    def tunnel_stop(self) -> dict[str, Any]:
        return self._tunnel.stop()

    def tunnel_status(self) -> dict[str, Any]:
        return self._tunnel.status()

    def open_url(self, url: str = "") -> dict[str, Any]:
        try:
            target = str(url or "").strip()
            if not re.match(r"^https?://", target, re.IGNORECASE):
                return {"ok": False, "error": "Ссылка должна начинаться с http:// или https://"}
            webbrowser.open(target)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def search_mods(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            payload = payload or {}
            source = str(payload.get("source") or "modrinth").strip().lower()
            query = str(payload.get("query") or "").strip()
            version = str(payload.get("version") or payload.get("mc_version") or "").strip()
            loader = str(payload.get("loader") or "").strip()
            limit = payload.get("limit", 30)
            offset = payload.get("offset", 0)
            if source != "modrinth":
                return {"ok": False, "error": "Пока поддерживается поиск только через Modrinth (бесплатно, без ключа)."}
            mc_dir = self._resolve_mc_dir(payload.get("mc_dir") or payload.get("minecraft_directory"))
            return mc.search_modrinth_mods(query=query, mc_version=version, loader=loader, limit=limit, offset=offset, mc_dir=str(mc_dir))
        except Exception as exc:
            return {"ok": False, "error": f"Не удалось выполнить поиск модов: {exc}"}

    def get_mod_dependencies(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            payload = payload or {}
            slug = str(payload.get("slug") or payload.get("project_id") or "").strip()
            version = str(payload.get("version") or payload.get("mc_version") or "").strip()
            loader = str(payload.get("loader") or "Fabric").strip() or "Fabric"
            mc_dir = self._resolve_mc_dir(payload.get("mc_dir") or payload.get("minecraft_directory"))
            if not slug:
                return {"ok": False, "error": "Не выбран мод."}
            if not version:
                return {"ok": False, "error": "Выбери версию Minecraft."}
            return mc.resolve_mod_dependencies(slug, version, loader, str(mc_dir))
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def install_mod(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            if self._operation is not None and self._operation.is_alive():
                return {"ok": False, "error": "Уже выполняется другая операция. Дождись завершения."}
            payload = payload or {}
            slug = str(payload.get("slug") or payload.get("project_id") or "").strip()
            version = str(payload.get("version") or payload.get("mc_version") or "").strip()
            loader = str(payload.get("loader") or "Fabric").strip() or "Fabric"
            mc_dir = self._resolve_mc_dir(payload.get("mc_dir") or payload.get("minecraft_directory"))
            title = str(payload.get("title") or slug or "Мод").strip()
            install_deps = bool(payload.get("install_deps") or payload.get("confirm_deps"))
            if not slug:
                return {"ok": False, "error": "Не выбран мод для установки."}
            if not version:
                return {"ok": False, "error": "Выбери версию Minecraft."}

            dep_info = mc.resolve_mod_dependencies(slug, version, loader, str(mc_dir))
            missing = dep_info.get("missing") or []
            if missing and not install_deps:
                names = ", ".join([str(m.get("title") or m.get("slug") or "зависимость") for m in missing[:6]])
                more = "" if len(missing) <= 6 else f" и ещё {len(missing) - 6}"
                return {
                    "ok": False,
                    "needs_deps": True,
                    "missing": missing,
                    "message": f"Для «{title}» нужны зависимости: {names}{more}.",
                }

            if not self._try_busy(f"Скачиваю мод {title}..."):
                return {"ok": False, "error": "Уже выполняется другая операция. Дождись завершения."}

            def worker() -> None:
                try:
                    self._emit("status", {"text": f"Скачиваю мод {title}...", "percent": 5, "state": "busy"})
                    result = mc.install_modrinth_mod(slug, version, loader, str(mc_dir), install_deps=install_deps, project_title=title)
                    if result.get("ok"):
                        msg = result.get("message") or "Мод установлен."
                        if result.get("warning"):
                            msg = msg + " " + result["warning"]
                        self._emit("status", {"text": msg, "percent": 100, "state": "ok"})
                        result["message"] = msg
                    else:
                        self._emit("status", {"text": result.get("error") or "Не удалось установить мод.", "percent": 0, "state": "error"})
                    self._emit("mod_done", result)
                except Exception as exc:
                    err = {"ok": False, "error": str(exc), "slug": slug}
                    self._emit("status", {"text": str(exc), "percent": 0, "state": "error"})
                    self._emit("mod_done", err)
                finally:
                    self._release_busy()

            self._operation = threading.Thread(target=worker, daemon=True, name="veloce-mod-install")
            self._operation.start()
            return {"ok": True, "message": f"Устанавливаю мод «{title}»..."}
        except Exception as exc:
            self._release_busy()
            return {"ok": False, "error": str(exc)}


def mc_all_loaders() -> set[str]:
    return {item["value"] for item in BUILD_LOADERS if item.get("supported")}


def start_static_server(directory: Path) -> tuple[ThreadingHTTPServer, int]:
    handler = partial(QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port


def main() -> None:
    try:
        store.init_db()
    except Exception as exc:
        print(f"Veloce Launcher: failed to init database: {exc}", flush=True)
    web_dir = resource_path("web")
    if not web_dir.exists():
        web_dir = get_base_dir() / "web"
    if not web_dir.exists():
        raise FileNotFoundError(f"Web UI not found: {web_dir}")
    _server, port = start_static_server(resource_path())
    url = f"http://127.0.0.1:{port}/web/index.html"
    api = Api()
    window = webview.create_window(
        APP_NAME, url=url, js_api=api, width=1320, height=840, min_size=(1080, 700),
        background_color="#14161a", text_select=False, frameless=True, easy_drag=False,
    )
    api.set_window(window)
    icon_path = resource_path("assets", "icon.ico")
    icon = str(icon_path) if icon_path.exists() else None
    webview.start(debug=False, icon=icon)


if __name__ == "__main__":
    main()
