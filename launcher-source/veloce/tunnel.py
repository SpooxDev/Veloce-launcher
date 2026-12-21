"""Veloce LAN — self-written peer-to-peer (relay) network for Minecraft LAN worlds.

Both players use Veloce Launcher, no external VPN client or account is needed.
The host creates a room, the friend joins by a 6-character code.  Traffic of the
host's Minecraft LAN port is tunnelled as TCP-over-MQTT through free public MQTT
brokers (no registration), and the friend's launcher opens a local TCP listener
so Minecraft can connect to ``127.0.0.1:<port>``.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import socket
import struct
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

# Public, free, account-less MQTT brokers (plain TCP, port 1883).
BROKERS: list[tuple[str, int]] = [
    ("broker.hivemq.com", 1883),
    ("broker.emqx.io", 1883),
    ("test.mosquitto.org", 1883),
]

ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_RE = re.compile(r"^[A-Z0-9]{6}$")
TOPIC_ROOT = "vl/1"

# Binary frame: magic(4) type(1) cid(4) sid(4) seq(4) length(2) payload
FRAME_MAGIC = b"VLN1"
_FRAME_HDR = struct.Struct("!4sBIIIH")

MSG_HELLO = 1
MSG_WELCOME = 2
MSG_OPEN = 3
MSG_OPENED = 4
MSG_DATA = 5
MSG_ACK = 6
MSG_FIN = 7
MSG_RESET = 8
MSG_PRESENCE = 9
MSG_LEAVE = 10

CHUNK_SIZE = 8192
WINDOW_FRAMES = 48
ACK_EVERY = 4
BROKER_WAIT_SECONDS = 4.5
JOIN_TIMEOUT_SECONDS = 28.0
PRESENCE_EVERY_SECONDS = 2.5
PRESENCE_TIMEOUT_SECONDS = 10.0
MAX_PENDING_QOS1 = 2000

_LAN_PORT_RE = re.compile(
    r"(?:Started serving on|Local game hosted on port|Started on port|Server started on port|Listening on port)\s*[#:]?\s*(\d{2,5})",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------- helpers
def normalize_room(value: Any) -> str:
    text = re.sub(r"[\s\-_]", "", str(value or "").upper())
    return text if ROOM_RE.fullmatch(text) else ""


def generate_room() -> str:
    return "".join(secrets.choice(ROOM_ALPHABET) for _ in range(6))


def _frame(ftype: int, cid: int, sid: int, seq: int = 0, payload: bytes = b"") -> bytes:
    if len(payload) > 65535:
        raise ValueError("frame too large")
    return _FRAME_HDR.pack(FRAME_MAGIC, ftype, cid & 0xFFFFFFFF, sid & 0xFFFFFFFF, seq & 0xFFFFFFFF, len(payload)) + payload


def _unframe(raw: bytes) -> tuple[int, int, int, int, bytes] | None:
    if len(raw) < _FRAME_HDR.size:
        return None
    magic, ftype, cid, sid, seq, length = _FRAME_HDR.unpack_from(raw, 0)
    if magic != FRAME_MAGIC or _FRAME_HDR.size + length != len(raw):
        return None
    return ftype, cid, sid, seq, raw[_FRAME_HDR.size:]


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value % 128
        value //= 128
        if value > 0:
            byte |= 0x80
        out.append(byte)
        if value == 0:
            return bytes(out)


def _mqtt_str(text: str) -> bytes:
    data = text.encode("utf-8")
    return struct.pack("!H", len(data)) + data


# ---------------------------------------------------------------------- MQTT 3.1.1 client
class _BrokerClient:
    """Minimal MQTT 3.1.1 client (QoS 0/1, clean session) over a plain TCP socket."""

    def __init__(self, host: str, port: int, on_message: Callable[[str, bytes], None],
                 on_close: Callable[[str], None]) -> None:
        self.host = host
        self.port = port
        self._on_message = on_message
        self._on_close = on_close
        self._sock: socket.socket | None = None
        self._send_lock = threading.RLock()
        self._stop = threading.Event()
        self._connected = False
        self._closed_notified = False
        self._pending: dict[int, list[Any]] = {}
        self._next_pid = 0
        self._sub_events: dict[int, threading.Event] = {}
        self._sub_results: dict[int, int] = {}
        self._recent_in: deque[int] = deque(maxlen=128)
        self._recent_in_set: set[int] = set()
        self._last_rx = 0.0
        self._last_ping = 0.0
        self._reader: threading.Thread | None = None
        self._pinger: threading.Thread | None = None
        self._client_id = "vl" + secrets.token_hex(7)

    def alive(self) -> bool:
        return self._connected and not self._stop.is_set()

    def connect(self, timeout: float = 6.0) -> None:
        sock = socket.create_connection((self.host, self.port), timeout=timeout)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        sock.settimeout(0.25)
        self._sock = sock
        self._stop.clear()
        body = b"\x00\x04MQTT\x04\x02\x00\x1e" + _mqtt_str(self._client_id)
        self._send_packet(0x10, body)
        deadline = time.time() + timeout
        ftype, _flags, data = self._read_packet(deadline)
        if ftype != 2 or len(data) < 2 or data[1] != 0:
            self._close_internal(notify=False)
            raise ConnectionError("relay отклонил подключение")
        self._last_rx = time.time()
        self._last_ping = self._last_rx
        self._connected = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True, name="veloce-mqtt-read")
        self._pinger = threading.Thread(target=self._ping_loop, daemon=True, name="veloce-mqtt-ping")
        self._reader.start()
        self._pinger.start()

    # -- low level
    def _send_packet(self, first: int, body: bytes) -> None:
        packet = bytes([first]) + _varint(len(body)) + body
        with self._send_lock:
            sock = self._sock
            if sock is None or self._stop.is_set():
                raise ConnectionError("relay не подключён")
            sock.sendall(packet)

    def _recv_exact(self, n: int, deadline: float | None = None) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            if self._stop.is_set():
                raise ConnectionError("closed")
            sock = self._sock
            if sock is None:
                raise ConnectionError("closed")
            try:
                chunk = sock.recv(n - len(buf))
            except socket.timeout:
                if deadline is not None and time.time() > deadline:
                    raise TimeoutError("relay timeout")
                continue
            except OSError as exc:
                raise ConnectionError(str(exc))
            if not chunk:
                raise ConnectionError("relay закрыл соединение")
            buf.extend(chunk)
        return bytes(buf)

    def _read_packet(self, deadline: float | None = None) -> tuple[int, int, bytes]:
        first = self._recv_exact(1, deadline)[0]
        remaining = 0
        multiplier = 1
        for _ in range(4):
            byte = self._recv_exact(1, deadline)[0]
            remaining += (byte & 0x7F) * multiplier
            if not (byte & 0x80):
                break
            multiplier *= 128
        else:
            raise ConnectionError("bad mqtt length")
        data = self._recv_exact(remaining, deadline) if remaining else b""
        return first >> 4, first & 0x0F, data

    def _alloc_pid_locked(self) -> int:
        for _ in range(65535):
            self._next_pid = (self._next_pid % 65535) + 1
            if self._next_pid not in self._pending:
                return self._next_pid
        raise ConnectionError("нет свободных MQTT packet id")

    # -- api
    def subscribe(self, topic: str, timeout: float = 6.0) -> None:
        event = threading.Event()
        with self._send_lock:
            pid = self._alloc_pid_locked()
            self._sub_events[pid] = event
        self._send_packet(0x82, struct.pack("!H", pid) + _mqtt_str(topic) + b"\x01")
        if not event.wait(timeout):
            with self._send_lock:
                self._sub_events.pop(pid, None)
            raise TimeoutError("relay не подтвердил подписку")
        with self._send_lock:
            rc = self._sub_results.pop(pid, 0x80)
            self._sub_events.pop(pid, None)
        if rc == 0x80:
            raise ConnectionError("relay отклонил подписку")

    def publish(self, topic: str, payload: bytes, qos: int = 1) -> None:
        topic_b = topic.encode("utf-8")
        while not self._stop.is_set():
            with self._send_lock:
                if len(self._pending) < MAX_PENDING_QOS1:
                    break
            time.sleep(0.02)
        with self._send_lock:
            sock = self._sock
            if sock is None or not self._connected or self._stop.is_set():
                raise ConnectionError("relay не подключён")
            pid = self._alloc_pid_locked() if qos else 0
            body = struct.pack("!H", len(topic_b)) + topic_b
            if qos:
                body += struct.pack("!H", pid)
            body += payload
            first = 0x30 | (qos << 1)
            packet = bytes([first]) + _varint(len(body)) + body
            if qos:
                self._pending[pid] = [body, first, time.time(), 0]
            try:
                sock.sendall(packet)
            except OSError as exc:
                raise ConnectionError(str(exc))

    # -- background threads
    def _read_loop(self) -> None:
        try:
            while not self._stop.is_set():
                ftype, flags, data = self._read_packet()
                self._last_rx = time.time()
                if ftype == 3:  # PUBLISH
                    qos = (flags >> 1) & 0x03
                    if len(data) < 2:
                        continue
                    tlen = struct.unpack_from("!H", data, 0)[0]
                    pos = 2
                    if pos + tlen > len(data):
                        continue
                    topic = data[pos:pos + tlen].decode("utf-8", "replace")
                    pos += tlen
                    pid = 0
                    if qos > 0:
                        if pos + 2 > len(data):
                            continue
                        pid = struct.unpack_from("!H", data, pos)[0]
                        pos += 2
                    payload = data[pos:]
                    if qos == 1:
                        self._send_packet(0x40, struct.pack("!H", pid))
                    elif qos == 2:
                        self._send_packet(0x50, struct.pack("!H", pid))
                    if qos > 0:
                        if pid in self._recent_in_set:
                            continue
                        if len(self._recent_in) == self._recent_in.maxlen:
                            old = self._recent_in[0]
                            self._recent_in_set.discard(old)
                        self._recent_in.append(pid)
                        self._recent_in_set.add(pid)
                    try:
                        self._on_message(topic, payload)
                    except Exception:
                        pass
                elif ftype == 4:  # PUBACK
                    if len(data) >= 2:
                        pid = struct.unpack_from("!H", data, 0)[0]
                        with self._send_lock:
                            self._pending.pop(pid, None)
                elif ftype == 9:  # SUBACK
                    if len(data) >= 3:
                        pid, rc = struct.unpack_from("!HB", data, 0)
                        with self._send_lock:
                            self._sub_results[pid] = rc
                            event = self._sub_events.get(pid)
                        if event is not None:
                            event.set()
                # PINGRESP (13) and anything else: _last_rx was refreshed above.
        except Exception as exc:
            if not self._stop.is_set():
                self._fail(f"Соединение с relay прервано: {exc}")

    def _ping_loop(self) -> None:
        while not self._stop.wait(1.5):
            now = time.time()
            if now - self._last_rx > 30:
                self._fail("Relay не отвечает (таймаут соединения).")
                return
            if now - self._last_ping > 8:
                try:
                    self._send_packet(0xC0, b"")
                    self._last_ping = now
                except Exception as exc:
                    self._fail(f"Relay: {exc}")
                    return
            # Retransmit QoS1 PUBLISH packets the broker did not acknowledge.
            expired: list[int] = []
            with self._send_lock:
                sock = self._sock
                if sock is None:
                    continue
                for pid, entry in list(self._pending.items()):
                    if now - entry[2] > 6.0:
                        entry[3] += 1
                        if entry[3] > 4:
                            expired.append(pid)
                            continue
                        entry[2] = now
                        body, first = entry[0], entry[1]
                        packet = bytes([first | 0x08]) + _varint(len(body)) + body
                        try:
                            sock.sendall(packet)
                        except Exception:
                            pass
            if expired:
                self._fail("Relay не подтверждает доставку данных.")
                return

    # -- shutdown
    def _fail(self, reason: str) -> None:
        self._close_internal(notify=True, reason=reason)

    def _close_internal(self, notify: bool, reason: str = "") -> None:
        self._stop.set()
        self._connected = False
        with self._send_lock:
            sock = self._sock
            self._sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass
        with self._send_lock:
            should_notify = notify and not self._closed_notified
            if should_notify:
                self._closed_notified = True
            events = list(self._sub_events.values())
        for event in events:
            event.set()
        if should_notify and self._on_close is not None:
            try:
                self._on_close(reason or "Соединение с relay закрыто.")
            except Exception:
                pass

    def close(self) -> None:
        if self._connected and not self._stop.is_set():
            try:
                self._send_packet(0xE0, b"")  # DISCONNECT
            except Exception:
                pass
        self._close_internal(notify=False)
        current = threading.current_thread()
        for thread in (self._reader, self._pinger):
            if thread is not None and thread is not current and thread.is_alive():
                thread.join(timeout=1.0)


# ---------------------------------------------------------------------- one active session
class _RelaySession:
    def __init__(self, manager: "LanNetworkManager", role: str, room: str, host_port: int, run_id: int) -> None:
        self.mgr = manager
        self.run_id = run_id
        self.role = role
        self.room = room
        self.host_port = host_port
        self.stop_event = threading.Event()
        self.client: _BrokerClient | None = None
        self.cid = secrets.randbits(32) or 1
        self._streams: dict[int, dict[str, Any]] = {}
        self._streams_lock = threading.RLock()
        self._stream_cond = threading.Condition(self._streams_lock)
        self._listener: socket.socket | None = None
        self._local_port = 0
        self._peers: set[int] = set()
        self._last_presence = 0.0
        self._welcome_event = threading.Event()
        self._welcome_lock = threading.Lock()
        self._welcome_info: dict[str, Any] | None = None
        self._discovering = False
        self._killed = threading.Event()
        self._failure = ""
        self._shutdown_lock = threading.Lock()
        self._stream_counter = 0
        self._warned_no_mc = False
        self._warned_open_fail = False

    # -- manager wrappers
    def _log(self, text: str) -> None:
        self.mgr.log(self.run_id, text)

    def _update(self, **fields: Any) -> None:
        self.mgr.update(self.run_id, **fields)

    # -- topics
    def _topic_host(self) -> str:
        return f"{TOPIC_ROOT}/{self.room}/h"

    def _topic_friend(self, cid: int) -> str:
        return f"{TOPIC_ROOT}/{self.room}/f/{cid:08x}"

    def _topic_presence(self) -> str:
        return f"{TOPIC_ROOT}/{self.room}/p"

    # -- failure / shutdown helpers
    def fail(self, reason: str) -> None:
        if self._killed.is_set():
            return
        self._failure = str(reason or "Ошибка сети.")
        self._killed.set()
        self.stop_event.set()
        self.mgr.fail(self.run_id, self._failure)
        self._log("Ошибка: " + self._failure)
        self._close_all_sockets()
        client = self.client
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    def _on_broker_close(self, reason: str) -> None:
        if self._discovering or self.stop_event.is_set() or self._killed.is_set():
            return
        self.fail(reason or "Соединение с relay потеряно.")

    def _close_all_sockets(self) -> None:
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.close()
            except Exception:
                pass
        with self._stream_cond:
            streams = list(self._streams.values())
            self._streams.clear()
            for st in streams:
                st["closed"] = True
                sock = st.get("sock")
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
                event = st.get("opened_event")
                if event is not None:
                    event.set()
            self._stream_cond.notify_all()

    def _shutdown(self) -> None:
        with self._shutdown_lock:
            client = self.client
            self.client = None
            alive = client is not None and client.alive() and not self._killed.is_set()
            if alive:
                try:
                    if self.role == "host":
                        client.publish(self._topic_presence(), _frame(MSG_PRESENCE, 0, 0, 0, b"0"), qos=1)
                        for st in list(self._streams.values()):
                            sid = st["sid"]
                            peer = st.get("peer_cid", self.cid)
                            client.publish(self._topic_friend(peer), _frame(MSG_RESET, peer, sid, 0, b""), qos=1)
                    else:
                        client.publish(self._topic_host(), _frame(MSG_LEAVE, self.cid, 0, 0, b""), qos=1)
                        for st in list(self._streams.values()):
                            sid = st["sid"]
                            client.publish(self._topic_host(), _frame(MSG_RESET, self.cid, sid, 0, b""), qos=1)
                except Exception:
                    pass
                time.sleep(0.12)
            self._close_all_sockets()
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass

    # -- frame senders
    def _send_control(self, ftype: int, peer_cid: int, sid: int, seq: int, payload: bytes, force: bool = False) -> bool:
        client = self.client
        if client is None:
            return False
        if not force and (self._killed.is_set() or not client.alive()):
            return False
        try:
            if self.role == "host":
                topic = self._topic_friend(peer_cid)
                out_cid = peer_cid
            else:
                topic = self._topic_host()
                out_cid = self.cid
            client.publish(topic, _frame(ftype, out_cid, sid, seq, payload), qos=1)
            return True
        except Exception as exc:
            if not self._killed.is_set():
                self.fail(f"Relay: {exc}")
            return False

    def _send_stream_frame(self, st: dict[str, Any], ftype: int, seq: int, payload: bytes) -> bool:
        return self._send_control(ftype, st.get("peer_cid", self.cid), st["sid"], seq, payload)

    # -- stream lifecycle
    def _new_stream(self, sid: int, sock: socket.socket, peer_cid: int) -> dict[str, Any]:
        return {
            "sid": sid,
            "sock": sock,
            "peer_cid": peer_cid,
            "opened": False,
            "opened_event": threading.Event(),
            "closed": False,
            "send_seq": 0,
            "acked": -1,
            "recv_expected": 0,
            "recv_since_ack": 0,
        }

    def _finish_send_side(self, sid: int, send_fin: bool) -> None:
        with self._stream_cond:
            st = self._streams.get(sid)
            if st is None or st["closed"]:
                return
            st["closed"] = True
            info = (st.get("peer_cid", self.cid), st["sid"], st["send_seq"])
            self._stream_cond.notify_all()
        if send_fin and not self._killed.is_set():
            self._send_control(MSG_FIN, info[0], info[1], info[2], b"")
        self._drop_stream_socket(sid)

    def _drop_stream(self, sid: int, send_reset: bool = False, reset_reason: bytes = b"") -> None:
        with self._stream_cond:
            st = self._streams.pop(sid, None)
            if st is None:
                return
            st["closed"] = True
            peer = st.get("peer_cid", self.cid)
            self._stream_cond.notify_all()
            event = st.get("opened_event")
        if event is not None:
            event.set()
        sock = st.get("sock")
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        if send_reset and not self._killed.is_set():
            self._send_control(MSG_RESET, peer, sid, 0, reset_reason[:200])

    def _drop_stream_socket(self, sid: int) -> None:
        with self._stream_cond:
            st = self._streams.pop(sid, None)
            if st is None:
                return
            sock = st.get("sock")
            self._stream_cond.notify_all()
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    # -- generic incoming stream frames (both roles)
    def _handle_stream_frame(self, ftype: int, cid: int, sid: int, seq: int, data: bytes) -> None:
        if self.stop_event.is_set():
            return
        if ftype == MSG_OPENED:
            if self.role != "join":
                return
            with self._streams_lock:
                st = self._streams.get(sid)
                if st is not None and not st["closed"]:
                    st["opened"] = True
                    st["opened_event"].set()
            return

        if ftype == MSG_OPEN:
            if self.role != "host":
                return
            with self._streams_lock:
                if sid in self._streams:
                    return
                st = self._new_stream(sid, None, cid)  # type: ignore[arg-type]
                self._streams[sid] = st
            threading.Thread(target=self._host_open_upstream, args=(sid, cid), daemon=True,
                             name=f"veloce-lan-open-{sid:x}").start()
            return

        if ftype == MSG_DATA:
            with self._streams_lock:
                st = self._streams.get(sid)
                if st is None or st["closed"] or not st["opened"] or st.get("sock") is None:
                    return
                if self.role == "host" and st.get("peer_cid") != cid:
                    return
                if seq < st["recv_expected"]:
                    return
                if seq > st["recv_expected"]:
                    bad = True
                else:
                    bad = False
                    st["recv_expected"] += 1
                    st["recv_since_ack"] += 1
                    sock = st["sock"]
                    need_ack = st["recv_since_ack"] >= ACK_EVERY
                    ack_seq = st["recv_expected"] - 1
                    if need_ack:
                        st["recv_since_ack"] = 0
            if bad:
                self._drop_stream(sid, send_reset=True, reset_reason="sequence gap".encode())
                return
            try:
                sock.sendall(data)
            except Exception:
                self._drop_stream(sid, send_reset=True)
                return
            if need_ack:
                self._send_control(MSG_ACK, cid if self.role == "host" else self.cid, sid, ack_seq, b"")
            return

        if ftype == MSG_ACK:
            with self._stream_cond:
                st = self._streams.get(sid)
                if st is not None and seq > st["acked"]:
                    st["acked"] = seq
                    self._stream_cond.notify_all()
            return

        if ftype == MSG_FIN:
            self._drop_stream(sid)
            return

        if ftype == MSG_RESET:
            self._drop_stream(sid)
            if self.role == "join" and data:
                try:
                    message = data.decode("utf-8", "replace")
                except Exception:
                    message = ""
                if message and not self._warned_no_mc:
                    self._warned_no_mc = True
                    self._log("Хост не смог подключиться к своему миру Minecraft. Проверь, что мир открыт для сети.")
            return

        if ftype == MSG_LEAVE:
            if self.role == "host" and cid in self._peers:
                self._peers.discard(cid)
                self._update(peers=len(self._peers))
                for sid, st in list(self._streams.items()):
                    if st.get("peer_cid") == cid:
                        self._drop_stream(sid)
                self._log("Друг отключился от комнаты.")

    # -- socket -> relay pump (one thread per stream)
    def _pump_socket_to_relay(self, st: dict[str, Any]) -> None:
        sid = st["sid"]
        sock: socket.socket = st["sock"]
        try:
            sock.settimeout(0.5)
        except Exception:
            pass
        try:
            while not self.stop_event.is_set():
                try:
                    data = sock.recv(CHUNK_SIZE)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
                with self._stream_cond:
                    while not self.stop_event.is_set() and not st["closed"]:
                        inflight = st["send_seq"] - (st["acked"] + 1)
                        if inflight < WINDOW_FRAMES:
                            break
                        self._stream_cond.wait(0.4)
                    if st["closed"] or self.stop_event.is_set():
                        return
                    seq = st["send_seq"]
                    st["send_seq"] += 1
                if not self._send_stream_frame(st, MSG_DATA, seq, data):
                    return
        finally:
            if not self.stop_event.is_set() and not st["closed"]:
                self._finish_send_side(sid, send_fin=True)

    # -- host side
    def _run_host(self) -> None:
        self._update(status="connecting", room=self.room, broker="")
        client = self._connect_any(self._on_host_message)
        if client is None:
            return
        self.client = client
        if self.stop_event.is_set():
            self._shutdown()
            return
        try:
            client.subscribe(self._topic_host())
        except Exception as exc:
            self.fail(f"Relay не принял подписку: {exc}")
            return
        self._update(status="online", room=self.room, address="", broker=client.host,
                     local_port=self.host_port, host_port=self.host_port, peers=0)
        self._log(f"Relay: {client.host}. Комната {self.room} создана.")
        self._log(f"Передай другу код {self.room}: у него в лаунчере «Туннель» → «Подключиться».")
        threading.Thread(target=self._host_heartbeat_loop, daemon=True, name="veloce-lan-hb").start()
        while not self.stop_event.wait(0.3):
            if self._killed.is_set():
                break
        self._shutdown()

    def _connect_any(self, on_message: Callable[[str, bytes], None]) -> _BrokerClient | None:
        errors: list[str] = []
        for host, port in BROKERS:
            if self.stop_event.is_set():
                return None
            client = _BrokerClient(host, port, on_message, self._on_broker_close)
            try:
                client.connect(timeout=5.0)
                return client
            except Exception as exc:
                errors.append(f"{host}: {exc}")
                try:
                    client.close()
                except Exception:
                    pass
        if self.stop_event.is_set():
            return None
        self.fail("Не удалось подключиться к relay (" + "; ".join(errors[-2:]) + "). Проверь интернет и попробуй снова.")
        return None

    def _host_heartbeat_loop(self) -> None:
        while not self.stop_event.wait(PRESENCE_EVERY_SECONDS):
            client = self.client
            if client is None or self._killed.is_set() or not client.alive():
                return
            try:
                client.publish(self._topic_presence(), _frame(MSG_PRESENCE, 0, 0, 0, b"1"), qos=0)
            except Exception:
                return

    def _on_host_message(self, topic: str, payload: bytes) -> None:
        if self.stop_event.is_set() or self._killed.is_set():
            return
        frame = _unframe(payload)
        if frame is None:
            return
        ftype, cid, sid, seq, data = frame
        if ftype == MSG_HELLO:
            if not cid:
                return
            info = {"port": self.host_port, "broker": f"{self.client.host}:{self.client.port}" if self.client else "", "v": 1}
            self._send_control(MSG_WELCOME, cid, 0, 0, json.dumps(info).encode("utf-8"))
            if cid not in self._peers:
                self._peers.add(cid)
                self._update(peers=len(self._peers))
                self._log(f"Друг подключился к комнате (ID {cid:08x}).")
            return
        if ftype in (MSG_OPEN, MSG_DATA, MSG_ACK, MSG_FIN, MSG_RESET, MSG_LEAVE):
            self._handle_stream_frame(ftype, cid, sid, seq, data)

    def _host_open_upstream(self, sid: int, cid: int) -> None:
        reason = b""
        sock: socket.socket | None = None
        try:
            sock = socket.create_connection(("127.0.0.1", self.host_port), timeout=8.0)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception as exc:
            reason = str(exc).encode("utf-8", "replace")[:180]
            sock = None
        if sock is None or self.stop_event.is_set() or self._killed.is_set():
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            self._drop_stream(sid)
            self._send_control(MSG_RESET, cid, sid, 0, reason)
            if not self._warned_no_mc and not self.stop_event.is_set():
                self._warned_no_mc = True
                self._log(f"Minecraft не принимает подключения на порту {self.host_port}. Открыт ли мир для сети?")
            return
        with self._streams_lock:
            st = self._streams.get(sid)
            if st is None or st["closed"]:
                try:
                    sock.close()
                except Exception:
                    pass
                return
            st["sock"] = sock
            st["opened"] = True
        self._send_control(MSG_OPENED, cid, sid, 0, b"")
        self._stream_counter += 1
        self._log(f"Minecraft-подключение #{self._stream_counter} открыто (127.0.0.1:{self.host_port}).")
        self._pump_socket_to_relay(st)

    # -- join side
    def _run_join(self) -> None:
        self._update(status="connecting", room=self.room, broker="")
        deadline = time.time() + JOIN_TIMEOUT_SECONDS
        client: _BrokerClient | None = None
        while client is None and not self.stop_event.is_set() and not self._killed.is_set() and time.time() < deadline:
            for host, port in BROKERS:
                if self.stop_event.is_set() or self._killed.is_set() or time.time() >= deadline:
                    break
                self._discovering = True
                cand = _BrokerClient(host, port, self._on_join_message, self._on_broker_close)
                try:
                    cand.connect(timeout=5.0)
                    cand.subscribe(self._topic_friend(self.cid))
                    cand.subscribe(self._topic_presence())
                except Exception as exc:
                    self._log(f"Relay {host} недоступен: {exc}")
                    try:
                        cand.close()
                    except Exception:
                        pass
                    continue
                with self._welcome_lock:
                    self._welcome_info = None
                self._welcome_event.clear()
                self._update(broker=host)
                self._log(f"Relay: {host}. Ищу комнату {self.room}...")
                wait_until = time.time() + BROKER_WAIT_SECONDS
                hello = _frame(MSG_HELLO, self.cid, 0, 0, json.dumps({"v": 1}).encode("utf-8"))
                while not self.stop_event.is_set() and not self._killed.is_set() and time.time() < wait_until:
                    try:
                        cand.publish(self._topic_host(), hello, qos=1)
                    except Exception as exc:
                        self._log(f"Relay {host}: {exc}")
                        break
                    if self._welcome_event.wait(1.4):
                        break
                    if not cand.alive():
                        break
                with self._welcome_lock:
                    info = self._welcome_info
                if info is not None and cand.alive():
                    self._discovering = False
                    client = cand
                    break
                try:
                    cand.close()
                except Exception:
                    pass
                self._update(broker="")
                if self._killed.is_set() or self.stop_event.is_set():
                    break
            if client is None and not self.stop_event.is_set() and not self._killed.is_set() and time.time() < deadline:
                self._log("Хост пока не отвечает, пробую relay ещё раз...")
            elif client is None:
                break
        if client is None:
            if not self.stop_event.is_set() and not self._killed.is_set():
                self.fail(f"Не удалось найти комнату {self.room}. Проверь код и что хост создал сеть.")
            return
        self.client = client
        if self.stop_event.is_set() or self._killed.is_set():
            try:
                client.close()
            except Exception:
                pass
            return
        try:
            target = int(info.get("port") or 0)
        except Exception:
            target = 0
        if not (1 <= target <= 65535):
            self.fail("Хост передал некорректный порт Minecraft.")
            return
        try:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", target))
                local_port = target
            except OSError:
                listener.bind(("127.0.0.1", 0))
                local_port = listener.getsockname()[1]
            listener.listen(16)
            listener.settimeout(0.4)
        except Exception as exc:
            self.fail(f"Не удалось открыть локальный порт для Minecraft: {exc}")
            return
        self._listener = listener
        self._local_port = local_port
        self._last_presence = time.time()
        self._host_port = target
        address = f"127.0.0.1:{local_port}"
        self._update(status="online", room=self.room, broker=client.host, host_port=target,
                     local_port=local_port, address=address, peers=1)
        self._log(f"Комната {self.room} найдена. Хост открыл мир на порту {target}.")
        self._log(f"Готово! В Minecraft: Сетевая игра → Прямое подключение → {address}")
        self._log("Окно лаунчера не закрывай, пока играешь.")
        threading.Thread(target=self._accept_loop, daemon=True, name="veloce-lan-accept").start()
        threading.Thread(target=self._presence_watchdog, daemon=True, name="veloce-lan-presence").start()
        while not self.stop_event.wait(0.3):
            if self._killed.is_set():
                break
        self._shutdown()

    def _on_join_message(self, topic: str, payload: bytes) -> None:
        if self.stop_event.is_set() or self._killed.is_set():
            return
        frame = _unframe(payload)
        if frame is None:
            return
        ftype, cid, sid, seq, data = frame
        if ftype == MSG_WELCOME:
            if self.client is None:
                try:
                    info = json.loads(data.decode("utf-8"))
                except Exception:
                    return
                if not isinstance(info, dict):
                    return
                with self._welcome_lock:
                    if self._welcome_info is None:
                        self._welcome_info = info
                self._welcome_event.set()
            return
        if self.client is None:
            return
        if ftype == MSG_PRESENCE:
            if data == b"0":
                self.fail("Хост закрыл комнату.")
            else:
                self._last_presence = time.time()
            return
        if ftype in (MSG_OPENED, MSG_DATA, MSG_ACK, MSG_FIN, MSG_RESET):
            if self.role != "join":
                return
            if cid != self.cid:
                return
            self._handle_stream_frame(ftype, cid, sid, seq, data)

    def _presence_watchdog(self) -> None:
        while not self.stop_event.wait(1.0):
            if self._killed.is_set():
                return
            if self.client is not None and time.time() - self._last_presence > PRESENCE_TIMEOUT_SECONDS:
                self.fail("Хост перестал отвечать. Возможно, он закрыл комнату или потерял интернет.")
                return

    def _accept_loop(self) -> None:
        while not self.stop_event.is_set() and not self._killed.is_set():
            listener = self._listener
            if listener is None:
                break
            try:
                conn, _addr = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            while True:
                sid = secrets.randbits(32) or 1
                with self._streams_lock:
                    if sid not in self._streams:
                        st = self._new_stream(sid, conn, self.cid)
                        st["opened"] = False
                        self._streams[sid] = st
                        break
            self._send_control(MSG_OPEN, self.cid, sid, 0, b"")
            threading.Thread(target=self._join_stream_worker, args=(st,), daemon=True,
                             name=f"veloce-lan-s{sid:x}").start()

    def _join_stream_worker(self, st: dict[str, Any]) -> None:
        sid = st["sid"]
        if not st["opened_event"].wait(12.0) or self.stop_event.is_set() or st["closed"] or not st["opened"]:
            had_error = st["closed"] or not st["opened"]
            self._drop_stream(sid)
            if had_error and not self.stop_event.is_set() and not self._killed.is_set() and not self._warned_open_fail:
                self._warned_open_fail = True
                self._log("Не удалось открыть соединение с миром хоста. Проверь, что мир открыт для сети.")
            return
        self._pump_socket_to_relay(st)


# ---------------------------------------------------------------------- public manager
class LanNetworkManager:
    """Stateful manager behind the «Туннель» tab (Veloce LAN, self-written)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._session: _RelaySession | None = None
        self._thread: threading.Thread | None = None
        self._status = "idle"
        self._mode = ""
        self._room = ""
        self._address = ""
        self._host_port = 0
        self._local_port = 0
        self._broker = ""
        self._peers = 0
        self._error = ""
        self._log: list[str] = []
        self._started_at = 0.0
        self._run_id = 0
        self._callback: Callable[[str, dict[str, Any]], None] | None = None

    # -- helpers
    def _append_log(self, line: str) -> None:
        text = str(line or "").rstrip()
        if not text:
            return
        stamp = time.strftime("%H:%M:%S")
        with self._lock:
            self._log.append(f"[{stamp}] {text[-500:]}")
            if len(self._log) > 150:
                self._log = self._log[-150:]

    def _emit(self) -> None:
        callback = self._callback
        if callback is None:
            return
        try:
            callback("tunnel", self.status())
        except Exception:
            pass

    def log(self, run_id: int, line: str) -> None:
        with self._lock:
            if self._run_id != run_id:
                return
        self._append_log(line)
        self._emit()

    def update(self, run_id: int, **fields: Any) -> None:
        with self._lock:
            if self._run_id != run_id:
                return
            for key, value in fields.items():
                if hasattr(self, "_" + key):
                    setattr(self, "_" + key, value)
        self._emit()

    def fail(self, run_id: int, message: str) -> None:
        with self._lock:
            if self._run_id != run_id:
                return
            self._status = "error"
            self._error = str(message or "Ошибка сети.")
            self._address = ""
        self._emit()

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self._session is not None and self._status in ("starting", "connecting", "online")
            return {
                "ok": True,
                "running": running,
                "status": self._status,
                "mode": self._mode,
                "room": self._room,
                "address": self._address,
                "host_port": self._host_port,
                "local_port": self._local_port,
                "broker": self._broker,
                "peers": self._peers,
                "error": self._error,
                "started_at": self._started_at,
                "log": list(self._log[-80:]),
            }

    # -- start / stop
    def start(
        self,
        port: int = 0,
        mode: str = "host",
        room: str = "",
        callback: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        mode = str(mode or "host").strip().lower()
        if mode in ("create", "server"):
            mode = "host"
        elif mode in ("connect", "client", "friend"):
            mode = "join"
        if mode not in ("host", "join"):
            return {"ok": False, "error": "Неизвестный режим сети."}

        host_port = 0
        if mode == "host":
            try:
                host_port = int(port)
            except Exception:
                return {"ok": False, "error": "Укажи порт из Minecraft (например 51234)."}
            if host_port < 1 or host_port > 65535:
                return {"ok": False, "error": "Порт должен быть от 1 до 65535."}
            room_code = generate_room()
        else:
            room_code = normalize_room(room)
            if not room_code:
                return {"ok": False, "error": "Код комнаты — 6 символов (буквы и цифры)."}

        with self._lock:
            if self._session is not None and self._status in ("starting", "connecting", "online", "stopping"):
                return {"ok": False, "error": "Сеть уже запущена. Сначала останови её."}
            self._run_id += 1
            run_id = self._run_id
            self._log = []
            self._status = "starting"
            self._mode = mode
            self._room = room_code
            self._address = ""
            self._host_port = host_port
            self._local_port = host_port if mode == "host" else 0
            self._broker = ""
            self._peers = 0
            self._error = ""
            self._started_at = time.time()
            self._callback = callback
            session = _RelaySession(self, mode, room_code, host_port, run_id)
            self._session = session

        self._append_log("Создаю комнату..." if mode == "host" else f"Ищу комнату {room_code}...")
        self._emit()

        def target() -> None:
            try:
                if mode == "host":
                    session._run_host()
                else:
                    session._run_join()
            except Exception as exc:
                session.fail(str(exc))
            with self._lock:
                if self._run_id != run_id:
                    return
                if self._status not in ("error",):
                    self._status = "stopped"
                self._session = None
            self._emit()

        thread = threading.Thread(target=target, daemon=True, name="veloce-lan")
        with self._lock:
            self._thread = thread
        thread.start()
        return {"ok": True, "message": "Сеть запускается...", "status": self.status()}

    def stop(self, callback: Callable[[str, dict[str, Any]], None] | None = None) -> dict[str, Any]:
        with self._lock:
            session = self._session
            thread = self._thread
            if callback is not None:
                self._callback = callback
            if session is not None:
                self._status = "stopping"
        if session is not None:
            session.stop_event.set()
            session._shutdown()
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=4.0)
        with self._lock:
            self._session = None
            self._thread = None
            self._run_id += 1
            self._status = "stopped" if self._log else "idle"
            self._address = ""
            self._error = ""
            self._room = ""
            self._mode = ""
            self._host_port = 0
            self._local_port = 0
            self._broker = ""
            self._peers = 0
        if self._log:
            self._append_log("Сеть остановлена.")
        self._emit()
        return self.status()


def detect_lan_port(mc_dir: str | os.PathLike[str], max_age: float = 3600.0) -> int | None:
    """Read the latest Minecraft log and return the port opened via «Открыть для сети».

    Only a fresh log is considered (an old single-player session must not trigger warnings).
    """
    try:
        log_path = Path(mc_dir) / "logs" / "latest.log"
        if not log_path.is_file():
            return None
        if max_age and (time.time() - log_path.stat().st_mtime) > max_age:
            return None
        with open(log_path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - 256 * 1024))
            tail = fh.read().decode("utf-8", errors="replace")
        matches = _LAN_PORT_RE.findall(tail)
        if not matches:
            return None
        port = int(matches[-1])
        return port if 1 <= port <= 65535 else None
    except Exception:
        return None
