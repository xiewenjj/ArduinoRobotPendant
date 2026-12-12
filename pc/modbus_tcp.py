"""Small Modbus TCP client using only the Python standard library."""
from __future__ import annotations

import socket
import struct
import threading
import time


class ModbusError(Exception):
    pass


class ModbusTCPClient:
    """Reads one coil/input/register at a time (FC01..FC04)."""

    FUNCTION_CODES = {
        "coil": 1,
        "discrete_input": 2,
        "holding_register": 3,
        "input_register": 4,
    }

    def __init__(self, host: str, port: int = 502, unit_id: int = 1, timeout: float = 1.5):
        self.host = host
        self.port = int(port)
        self.unit_id = int(unit_id) & 0xFF
        self.timeout = float(timeout)
        self._transaction_id = 0
        self._lock = threading.Lock()

    @staticmethod
    def _recv_exact(sock: socket.socket, count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = sock.recv(count - len(data))
            if not chunk:
                raise ModbusError("PLC closed the Modbus TCP connection")
            data.extend(chunk)
        return bytes(data)

    def read_value(self, data_type: str, address: int) -> int:
        if data_type not in self.FUNCTION_CODES:
            raise ModbusError(f"Unsupported Modbus data type: {data_type}")
        function = self.FUNCTION_CODES[data_type]
        address = int(address)
        if not 0 <= address <= 65535:
            raise ModbusError("Modbus address must be in range 0..65535")
        with self._lock:
            self._transaction_id = (self._transaction_id + 1) & 0xFFFF
            tid = self._transaction_id
            # MBAP length = unit-id (1) + PDU (5): function/address/quantity.
            request = struct.pack(">HHHBBHH", tid, 0, 6, self.unit_id, function, address, 1)
            try:
                with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                    sock.settimeout(self.timeout)
                    sock.sendall(request)
                    header = self._recv_exact(sock, 7)
                    rx_tid, protocol, length, unit = struct.unpack(">HHHB", header)
                    if rx_tid != tid or protocol != 0 or unit != self.unit_id:
                        raise ModbusError("Invalid Modbus TCP response header")
                    if length < 2 or length > 260:
                        raise ModbusError("Invalid Modbus TCP response length")
                    pdu = self._recv_exact(sock, length - 1)
            except (OSError, socket.timeout) as exc:
                raise ModbusError(f"PLC connection failed: {exc}") from exc

            response_function = pdu[0]
            if response_function == (function | 0x80):
                code = pdu[1] if len(pdu) > 1 else -1
                raise ModbusError(f"PLC Modbus exception code: {code}")
            if response_function != function:
                raise ModbusError("Unexpected Modbus function in response")
            if data_type in ("coil", "discrete_input"):
                if len(pdu) < 3 or pdu[1] < 1:
                    raise ModbusError("Incomplete bit response from PLC")
                return 1 if (pdu[2] & 0x01) else 0
            if len(pdu) < 4 or pdu[1] < 2:
                raise ModbusError("Incomplete register response from PLC")
            return struct.unpack(">H", pdu[2:4])[0]


def compare_value(actual: int, operator: str, expected: int) -> bool:
    operations = {
        "==": lambda a, b: a == b,
        "!=": lambda a, b: a != b,
        ">": lambda a, b: a > b,
        "<": lambda a, b: a < b,
        ">=": lambda a, b: a >= b,
        "<=": lambda a, b: a <= b,
    }
    if operator not in operations:
        raise ModbusError(f"Unsupported comparator: {operator}")
    return bool(operations[operator](int(actual), int(expected)))


def wait_for_signal(step: dict, stop_event: threading.Event, notify, poll_interval: float = 0.25) -> bool:
    """Block until a Modbus condition matches, timeout expires, or stop is set.

    timeout=0 means wait indefinitely. `notify(message)` is called occasionally
    with readable status for the desktop UI.
    """
    timeout = max(0.0, float(step.get("timeout", 0)))
    started = time.monotonic()
    last_notice = 0.0
    client = ModbusTCPClient(
        str(step.get("host", "192.168.1.10")),
        int(step.get("port", 502)),
        int(step.get("unit_id", 1)),
    )
    while not stop_event.is_set():
        try:
            actual = client.read_value(str(step.get("data_type", "coil")), int(step.get("address", 0)))
            expected = int(step.get("value", 1))
            operator = str(step.get("operator", "=="))
            if compare_value(actual, operator, expected):
                notify(f"PLC 条件满足：当前值 {actual} {operator} {expected}")
                return True
            now = time.monotonic()
            if now - last_notice >= 2.0:
                notify(f"等待 PLC：当前值 {actual}，条件 {operator} {expected}")
                last_notice = now
        except ModbusError as exc:
            now = time.monotonic()
            if now - last_notice >= 3.0:
                notify(f"等待 PLC 通信：{exc}")
                last_notice = now
        if timeout > 0 and time.monotonic() - started >= timeout:
            notify("PLC 等待超时")
            return False
        stop_event.wait(poll_interval)
    return False
