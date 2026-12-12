"""Asynchronous TCP link to the ESP32 robot controller."""
from __future__ import annotations

import json
import queue
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class _Pending:
    event: threading.Event = field(default_factory=threading.Event)
    result: dict[str, Any] | None = None
    error: str | None = None


class RobotLink:
    def __init__(self, ui_events: queue.Queue):
        self.ui_events = ui_events
        self.tasks: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._worker, daemon=True, name="RobotTCPWorker")
        self._thread.start()
        self._connected = threading.Event()

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def connect(self, host: str, port: int = 5000) -> None:
        self.tasks.put(("connect", str(host).strip(), int(port), None))

    def disconnect(self) -> None:
        self.tasks.put(("disconnect", None, None, None))

    def send(self, command: dict, *, expect_reply: bool = False, timeout: float = 3.0):
        pending = _Pending() if expect_reply else None
        self.tasks.put(("send", command, timeout, pending))
        if pending is None:
            return None
        if not pending.event.wait(timeout + 1.0):
            raise TimeoutError("Robot controller did not respond in time")
        if pending.error:
            raise ConnectionError(pending.error)
        return pending.result or {}

    def _worker(self):
        sock: socket.socket | None = None
        rx = bytearray()
        while True:
            try:
                task = self.tasks.get(timeout=0.2)
            except queue.Empty:
                continue
            kind = task[0]
            if kind == "connect":
                _, host, port, _ = task
                self._close(sock)
                sock = None
                self._connected.clear()
                rx.clear()
                try:
                    sock = socket.create_connection((host, port), timeout=3.0)
                    sock.settimeout(2.5)
                    self._connected.set()
                    self.ui_events.put(("link", True, f"已连接 {host}:{port}"))
                    response = self._exchange(sock, rx, {"cmd": "HELLO"}, 2.5)
                    self.ui_events.put(("robot_reply", response))
                except Exception as exc:
                    self._close(sock)
                    sock = None
                    self._connected.clear()
                    self.ui_events.put(("link", False, f"连接失败：{exc}"))
            elif kind == "disconnect":
                self._close(sock)
                sock = None
                rx.clear()
                self._connected.clear()
                self.ui_events.put(("link", False, "已断开连接"))
            elif kind == "send":
                _, command, timeout, pending = task
                if sock is None or not self._connected.is_set():
                    message = "尚未连接机械臂控制器"
                    if pending:
                        pending.error = message
                        pending.event.set()
                    else:
                        self.ui_events.put(("link_error", message))
                    continue
                try:
                    sock.settimeout(float(timeout))
                    response = self._exchange(sock, rx, command, float(timeout))
                    if pending:
                        pending.result = response
                        pending.event.set()
                    self.ui_events.put(("robot_reply", response))
                except Exception as exc:
                    self._close(sock)
                    sock = None
                    self._connected.clear()
                    if pending:
                        pending.error = str(exc)
                        pending.event.set()
                    self.ui_events.put(("link", False, f"通信中断：{exc}"))

    @staticmethod
    def _close(sock: socket.socket | None):
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    @staticmethod
    def _exchange(sock: socket.socket, rx: bytearray, command: dict, timeout: float) -> dict:
        payload = json.dumps(command, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        sock.sendall(payload)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            newline = rx.find(b"\n")
            if newline >= 0:
                line = bytes(rx[:newline]).strip()
                del rx[:newline + 1]
                if not line:
                    continue
                try:
                    return json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ValueError(f"Invalid controller response: {exc}") from exc
            try:
                chunk = sock.recv(2048)
                if not chunk:
                    raise ConnectionError("Controller closed the connection")
                rx.extend(chunk)
                if len(rx) > 8192:
                    raise ValueError("Controller response buffer overflow")
            except socket.timeout:
                continue
        raise TimeoutError("Controller response timeout")
