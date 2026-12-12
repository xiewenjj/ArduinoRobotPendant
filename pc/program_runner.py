"""Background execution of saved robot programs."""
from __future__ import annotations

import threading
import time
from typing import Callable

from modbus_tcp import wait_for_signal


class ProgramRunner(threading.Thread):
    def __init__(self, steps: list[dict], robot_link, ui_events, stop_event: threading.Event):
        super().__init__(daemon=True, name="RobotProgramRunner")
        self.steps = [dict(item) for item in steps]
        self.robot_link = robot_link
        self.ui_events = ui_events
        self.stop_event = stop_event

    def notify(self, message: str):
        self.ui_events.put(("program_status", message))

    def _request(self, command: dict, timeout: float = 3.0) -> dict:
        return self.robot_link.send(command, expect_reply=True, timeout=timeout)

    def _wait_move_complete(self, max_wait: float = 120.0) -> bool:
        started = time.monotonic()
        while not self.stop_event.is_set():
            response = self._request({"cmd": "GET_STATUS"}, timeout=3.0)
            if not response.get("ok", False):
                raise RuntimeError(response.get("error", "Controller status error"))
            if not bool(response.get("moving", False)):
                return True
            if time.monotonic() - started > max_wait:
                raise TimeoutError("机械臂动作等待超时")
            self.stop_event.wait(0.2)
        return False

    def run(self):
        result = "程序已停止"
        try:
            total = len(self.steps)
            for index, step in enumerate(self.steps, start=1):
                if self.stop_event.is_set():
                    break
                kind = str(step.get("type", ""))
                self.notify(f"执行步骤 {index}/{total}：{step.get('name', kind)}")
                if kind == "MOVEJ":
                    joints = [float(v) for v in step.get("joints", [90, 90, 90, 90, 45])]
                    response = self._request({"cmd": "MOVEJ", "joints": joints, "speed": float(step.get("speed", 60))})
                    if not response.get("ok", False):
                        raise RuntimeError(response.get("error", "MOVEJ command rejected"))
                    if not self._wait_move_complete():
                        break
                elif kind == "GRIP":
                    response = self._request({"cmd": "GRIP", "angle": float(step.get("angle", 120)), "speed": float(step.get("speed", 90))})
                    if not response.get("ok", False):
                        raise RuntimeError(response.get("error", "GRIP command rejected"))
                    if not self._wait_move_complete():
                        break
                elif kind == "DELAY":
                    duration = max(0.0, float(step.get("seconds", 1.0)))
                    self.notify(f"延时 {duration:g} 秒")
                    if self.stop_event.wait(duration):
                        break
                elif kind == "WAIT_PLC":
                    self.notify("等待 PLC 条件成立，满足后自动继续")
                    matched = wait_for_signal(step, self.stop_event, self.notify)
                    if not matched:
                        if self.stop_event.is_set():
                            break
                        raise TimeoutError("等待 PLC 信号超时或通信失败")
                else:
                    raise ValueError(f"未知程序指令：{kind}")
            else:
                result = "程序执行完成"
        except Exception as exc:
            result = f"程序异常：{exc}"
        finally:
            self.ui_events.put(("program_done", result))
