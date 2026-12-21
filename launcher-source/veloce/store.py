"""SQLite storage: settings, builds, servers and launch history."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .paths import get_base_dir, get_default_minecraft_dir

DEFAULT_JVM_ARGS = (
    "-XX:+UseG1GC -XX:+UnlockExperimentalVMOptions -XX:G1NewSizePercent=20 "
    "-XX:G1ReservePercent=20 -XX:MaxGCPauseMillis=50 -XX:G1HeapRegionSize=32M"
)
BUILD_LOADERS = ("Vanilla", "Fabric", "Forge", "NeoForge", "Quilt")
ACCENTS = ("green", "purple", "blue", "gold")
BACKGROUNDS = (
    "bg_forest.jpg",
    "bg_cherry.jpg",
    "bg_night.jpg",
    "bg_day.jpg",
    "bg_cave.jpg",
    "bg_nether.jpg",
    "bg_end.jpg",
    "bg_ocean.jpg",
    "bg_village.jpg",
)
BACKGROUND_ALIASES = {
    "bg_snow.jpg": "bg_day.jpg",
    "bg_sunrise.jpg": "bg_day.jpg",
    "bg_day.png": "bg_day.jpg",
}
LOADER_COVERS = {
    "Vanilla": "bg_forest.jpg",
    "Fabric": "bg_cherry.jpg",
    "Forge": "bg_nether.jpg",
    "NeoForge": "bg_cave.jpg",
    "Quilt": "bg_ocean.jpg",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "username": "",
    "nicks": [],
    "ram_gb": 4,
    "version": "1.21.4",
    "loader": "Vanilla",
    "minecraft_directory": get_default_minecraft_dir(),
    "java_path": "",
    "jvm_args": DEFAULT_JVM_ARGS,
    "close_on_launch": False,
    "show_snapshots": False,
    "background": "bg_forest.jpg",
    "accent": "green",
    "tunnel_port": "",
    "tunnel_mode": "localhost_run",
    "tunnel_host": "127.0.0.1",
}

NICK_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")

_lock = threading.RLock()
_initialized = False


class StoreError(Exception):
    """User-facing storage/validation error."""


def get_db_path() -> Path:
    return get_base_dir() / "veloce.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _get_setting(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except (TypeError, ValueError):
        return row["value"]


def _set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def _add_column(cur: sqlite3.Cursor, table: str, column: str, ddl: str) -> None:
    columns = {row["name"] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def default_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg["nicks"] = []
    return cfg


def _clamp_ram(value: Any, fallback: int = 4) -> int:
    try:
        ram = int(value)
    except (TypeError, ValueError):
        ram = fallback
    return max(2, min(32, ram))


def _normalize_background(value: Any) -> str:
    name = str(value or "").strip()
    name = BACKGROUND_ALIASES.get(name, name)
    return name if name in BACKGROUNDS else "bg_forest.jpg"


def normalize_nicks(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, list):
        for item in value:
            nick = str(item or "").strip()
            if NICK_RE.fullmatch(nick) and nick.lower() not in {x.lower() for x in out}:
                out.append(nick)
    return out[:6]


def init_db(force: bool = False) -> None:
    global _initialized
    with _lock:
        if _initialized and not force:
            return
        conn = _connect()
        try:
            cur = conn.cursor()
            cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
            cur.execute(
                """CREATE TABLE IF NOT EXISTS builds (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    loader TEXT NOT NULL DEFAULT 'Vanilla',
                    ram_gb INTEGER NOT NULL DEFAULT 4,
                    description TEXT NOT NULL DEFAULT '',
                    cover TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS servers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    version TEXT NOT NULL DEFAULT '',
                    tag TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT ''
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    username TEXT,
                    version TEXT,
                    loader TEXT
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS friends (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )"""
            )
            _add_column(cur, "servers", "description", "TEXT NOT NULL DEFAULT ''")
            conn.commit()
            _migrate_legacy_json(conn)
            _seed_defaults(conn)
            conn.commit()
        finally:
            conn.close()
        _initialized = True


def _migrate_legacy_json(conn: sqlite3.Connection) -> None:
    """One-time import of veloce_config.json into SQLite."""
    stored = _get_setting(conn, "config")
    cfg = default_config()
    if isinstance(stored, dict):
        for key in cfg:
            if key in stored and stored[key] is not None:
                cfg[key] = stored[key]
    else:
        legacy = get_base_dir() / "veloce_config.json"
        if legacy.is_file():
            try:
                data = json.loads(legacy.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for key in cfg:
                        if key in data and data[key] is not None:
                            cfg[key] = data[key]
            except (OSError, ValueError):
                pass
    cfg = _sanitize_config(cfg)
    _set_setting(conn, "config", cfg)


def _sanitize_config(cfg: dict[str, Any]) -> dict[str, Any]:
    out = default_config()
    for key in out:
        if key in cfg and cfg[key] is not None:
            out[key] = cfg[key]
    out["ram_gb"] = _clamp_ram(out.get("ram_gb"), 4)
    if out.get("loader") not in BUILD_LOADERS:
        out["loader"] = "Vanilla"
    if out.get("accent") not in ACCENTS:
        out["accent"] = "green"
    out["background"] = _normalize_background(out.get("background"))
    nick = str(out.get("username") or "").strip()
    out["username"] = nick if NICK_RE.fullmatch(nick) else ""
    out["nicks"] = normalize_nicks(out.get("nicks"))
    if out["username"]:
        lower = {x.lower() for x in out["nicks"]}
        if out["username"].lower() not in lower:
            out["nicks"] = ([out["username"]] + out["nicks"])[:6]
    mode = str(out.get("tunnel_mode") or "localhost_run")
    out["tunnel_mode"] = mode if mode in ("localhost_run", "serveo") else "localhost_run"
    out["tunnel_host"] = str(out.get("tunnel_host") or "127.0.0.1").strip() or "127.0.0.1"
    out["tunnel_port"] = str(out.get("tunnel_port") or "").strip()
    return out


def _seed_defaults(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) AS c FROM builds").fetchone()["c"]
    if count == 0:
        cfg = _get_setting(conn, "config", default_config()) or default_config()
        version = str(cfg.get("version") or "1.21.4")
        ram = _clamp_ram(cfg.get("ram_gb"), 4)
        now = int(time.time())
        primary_id = uuid.uuid4().hex[:12]
        builds = [
            {
                "id": primary_id,
                "name": f"Minecraft {version}",
                "version": version,
                "loader": "Vanilla",
                "ram_gb": ram,
                "description": "Чистый Minecraft без модов",
                "cover": LOADER_COVERS["Vanilla"],
            },
            {
                "id": uuid.uuid4().hex[:12],
                "name": f"Fabric {version}",
                "version": version,
                "loader": "Fabric",
                "ram_gb": ram,
                "description": "Fabric и моды оптимизации",
                "cover": LOADER_COVERS["Fabric"],
            },
        ]
        for build in builds:
            conn.execute(
                "INSERT INTO builds(id, name, version, loader, ram_gb, description, cover, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    build["id"], build["name"], build["version"], build["loader"], build["ram_gb"],
                    build["description"], build["cover"], now, now,
                ),
            )
        _set_setting(conn, "active_build_id", primary_id)

    active_id = _get_setting(conn, "active_build_id")
    exists = active_id and conn.execute("SELECT 1 FROM builds WHERE id=?", (active_id,)).fetchone()
    if not exists:
        first = conn.execute("SELECT id FROM builds ORDER BY created_at ASC LIMIT 1").fetchone()
        if first:
            _set_setting(conn, "active_build_id", first["id"])


# ------------------------------------------------------------------ config

def load_config() -> dict[str, Any]:
    init_db()
    with _lock:
        conn = _connect()
        try:
            stored = _get_setting(conn, "config", {})
        finally:
            conn.close()
    cfg = stored if isinstance(stored, dict) else {}
    return _sanitize_config(cfg)


def save_config(cfg: dict[str, Any]) -> dict[str, Any]:
    init_db()
    current = load_config()
    merged = dict(current)
    for key in merged:
        if key in cfg and cfg[key] is not None:
            merged[key] = cfg[key]
    old_nick = str(current.get("username") or "").strip()
    new_nick = str(merged.get("username") or "").strip()
    if not NICK_RE.fullmatch(new_nick):
        new_nick = ""
    merged["username"] = new_nick
    nicks = normalize_nicks(merged.get("nicks"))
    if new_nick and new_nick.lower() != old_nick.lower():
        nicks = [new_nick] + [n for n in nicks if n.lower() != new_nick.lower()]
    elif new_nick:
        nicks = [new_nick] + [n for n in nicks if n.lower() != new_nick.lower()]
    merged["nicks"] = normalize_nicks(nicks)
    merged = _sanitize_config(merged)
    with _lock:
        conn = _connect()
        try:
            _set_setting(conn, "config", merged)
            conn.commit()
        finally:
            conn.close()
    return merged


# ------------------------------------------------------------------ builds

def _row_to_build(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "version": row["version"],
        "loader": row["loader"],
        "ram_gb": int(row["ram_gb"]),
        "description": row["description"] or "",
        "cover": row["cover"] or "",
    }


def get_builds() -> list[dict[str, Any]]:
    init_db()
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM builds ORDER BY created_at ASC").fetchall()
        finally:
            conn.close()
    return [_row_to_build(row) for row in rows]


def get_build(build_id: str) -> dict[str, Any] | None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM builds WHERE id=?", (build_id,)).fetchone()
        finally:
            conn.close()
    return _row_to_build(row) if row else None


def get_active_build_id() -> str | None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            active_id = _get_setting(conn, "active_build_id")
            if active_id and conn.execute("SELECT 1 FROM builds WHERE id=?", (active_id,)).fetchone():
                return active_id
            first = conn.execute("SELECT id FROM builds ORDER BY created_at ASC LIMIT 1").fetchone()
            if first:
                _set_setting(conn, "active_build_id", first["id"])
                conn.commit()
                return first["id"]
        finally:
            conn.close()
    return None


def set_active_build_id(build_id: str) -> None:
    with _lock:
        conn = _connect()
        try:
            _set_setting(conn, "active_build_id", build_id)
            conn.commit()
        finally:
            conn.close()


def save_build_record(build: dict[str, Any]) -> dict[str, Any]:
    init_db()
    now = int(time.time())
    with _lock:
        conn = _connect()
        try:
            existing = conn.execute("SELECT * FROM builds WHERE id=?", (build["id"],)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE builds SET name=?, version=?, loader=?, ram_gb=?, description=?, cover=?, updated_at=? "
                    "WHERE id=?",
                    (
                        build["name"], build["version"], build["loader"], build["ram_gb"],
                        build["description"], build["cover"], now, build["id"],
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO builds(id, name, version, loader, ram_gb, description, cover, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        build["id"], build["name"], build["version"], build["loader"], build["ram_gb"],
                        build["description"], build["cover"], now, now,
                    ),
                )
            conn.commit()
        finally:
            conn.close()
    return get_build(build["id"]) or build


def update_build_fields(build_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {"name", "version", "loader", "ram_gb", "description", "cover"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_build(build_id)
    init_db()
    with _lock:
        conn = _connect()
        try:
            exists = conn.execute("SELECT 1 FROM builds WHERE id=?", (build_id,)).fetchone()
            if not exists:
                return None
            assignments = ", ".join(f"{key}=?" for key in updates)
            values = list(updates.values()) + [int(time.time()), build_id]
            conn.execute(f"UPDATE builds SET {assignments}, updated_at=? WHERE id=?", values)
            conn.commit()
        finally:
            conn.close()
    return get_build(build_id)


def delete_build_record(build_id: str) -> None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM builds WHERE id=?", (build_id,))
            conn.commit()
        finally:
            conn.close()


# ------------------------------------------------------------------ servers

def get_servers() -> list[dict[str, Any]]:
    init_db()
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT id, name, ip, version, tag, description FROM servers ORDER BY id DESC").fetchall()
        finally:
            conn.close()
    return [dict(row) for row in rows]


def add_server(name: str, ip: str, version: str = "", tag: str = "", description: str = "") -> None:
    init_db()
    name = str(name or "").strip() or "Сервер"
    ip = str(ip or "").strip()
    if not ip:
        raise StoreError("Введите IP-адрес сервера.")
    if len(ip) > 128 or " " in ip:
        raise StoreError("IP-адрес указан неверно.")
    with _lock:
        conn = _connect()
        try:
            exists = conn.execute("SELECT 1 FROM servers WHERE lower(ip)=lower(?)", (ip,)).fetchone()
            if exists:
                raise StoreError("Этот сервер уже есть в списке.")
            conn.execute(
                "INSERT INTO servers(name, ip, version, tag, description) VALUES(?, ?, ?, ?, ?)",
                (name[:48], ip, str(version or "").strip()[:24], str(tag or "").strip()[:24], str(description or "").strip()[:160]),
            )
            conn.commit()
        finally:
            conn.close()


def remove_server(server_id: int) -> None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM servers WHERE id=?", (int(server_id),))
            conn.commit()
        finally:
            conn.close()


# ------------------------------------------------------------------ friends

FRIEND_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")


def get_friends() -> list[dict[str, Any]]:
    init_db()
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT id, name, created_at FROM friends ORDER BY id DESC").fetchall()
        finally:
            conn.close()
    return [dict(row) for row in rows]


def add_friend(name: str) -> None:
    init_db()
    nick = str(name or "").strip()
    if not FRIEND_NAME_RE.fullmatch(nick):
        raise StoreError("Ник друга: 1–16 символов, только латиница, цифры и «_».")
    with _lock:
        conn = _connect()
        try:
            exists = conn.execute("SELECT 1 FROM friends WHERE lower(name)=lower(?)", (nick,)).fetchone()
            if exists:
                raise StoreError("Этот игрок уже есть в списке друзей.")
            conn.execute("INSERT INTO friends(name, created_at) VALUES(?, ?)", (nick, int(time.time())))
            conn.commit()
        finally:
            conn.close()


def remove_friend(friend_id: int) -> None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM friends WHERE id=?", (int(friend_id),))
            conn.commit()
        finally:
            conn.close()


# ------------------------------------------------------------------ history

def add_history(username: str, version: str, loader: str) -> None:
    init_db()
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO history(ts, username, version, loader) VALUES(?, ?, ?, ?)",
                (int(time.time()), username, version, loader),
            )
            conn.execute("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY ts DESC LIMIT 100)")
            conn.commit()
        finally:
            conn.close()


def get_history(limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, ts, username, version, loader FROM history ORDER BY ts DESC LIMIT ?", (int(limit),)
            ).fetchall()
        finally:
            conn.close()
    return [dict(row) for row in rows]
