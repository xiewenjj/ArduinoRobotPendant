"""Network settings defaults, normalization and validation for ArmTwin Studio."""
from __future__ import annotations

import ipaddress
from copy import deepcopy
from typing import Any

DEFAULT_NETWORK_CONFIG: dict[str, Any] = {
    "wifi": {
        "ssid": "ArmTwin-ESP32",
        "password": "ArmTwin123",
        "ip": "192.168.4.1",
        "gateway": "192.168.4.1",
        "subnet": "255.255.255.0",
    },
    "ethernet": {
        "dhcp": False,
        "ip": "192.168.1.177",
        "gateway": "192.168.1.1",
        "subnet": "255.255.255.0",
        "dns": "192.168.1.1",
    },
}


def normalize_network_config(value: Any = None) -> dict[str, Any]:
    """Merge a possibly partial config with defaults without mutating the input."""
    result = deepcopy(DEFAULT_NETWORK_CONFIG)
    if not isinstance(value, dict):
        return result
    for section in ("wifi", "ethernet"):
        supplied = value.get(section)
        if isinstance(supplied, dict):
            result[section].update(supplied)
    result["ethernet"]["dhcp"] = bool(result["ethernet"].get("dhcp", False))
    for section in ("wifi", "ethernet"):
        for key, item in result[section].items():
            if key != "dhcp":
                result[section][key] = str(item).strip()
    return result


def _ipv4(value: str, label: str) -> ipaddress.IPv4Address:
    try:
        address = ipaddress.ip_address(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{label} 不是有效的 IPv4 地址") from exc
    if not isinstance(address, ipaddress.IPv4Address):
        raise ValueError(f"{label} 必须使用 IPv4 地址")
    if address.is_unspecified or address.is_multicast or address.is_loopback:
        raise ValueError(f"{label} 不能使用该保留地址")
    return address


def validate_network_config(value: Any) -> dict[str, Any]:
    """Return normalized valid settings or raise ValueError with a Chinese hint."""
    config = normalize_network_config(value)
    wifi = config["wifi"]
    ethernet = config["ethernet"]

    ssid = wifi["ssid"]
    password = wifi["password"]
    if not ssid or len(ssid.encode("utf-8")) > 32:
        raise ValueError("Wi-Fi 名称必须为 1–32 个 UTF-8 字节")
    if not 8 <= len(password.encode("utf-8")) <= 63:
        raise ValueError("Wi-Fi 密码必须为 8–63 个 UTF-8 字节")

    wifi_ip = _ipv4(wifi["ip"], "Wi-Fi 热点 IP")
    wifi_gateway = _ipv4(wifi["gateway"], "Wi-Fi 网关")
    try:
        wifi_network = ipaddress.IPv4Network((wifi_ip, wifi["subnet"]), strict=False)
    except ValueError as exc:
        raise ValueError("Wi-Fi 子网掩码无效") from exc
    if wifi_network.prefixlen < 24 or wifi_network.prefixlen > 28:
        raise ValueError("ESP32 Wi-Fi 热点子网掩码必须为 /24 到 /28（例如 255.255.255.0）")
    if wifi_gateway not in wifi_network:
        raise ValueError("Wi-Fi 网关必须与热点 IP 位于同一网段")

    if not ethernet["dhcp"]:
        eth_ip = _ipv4(ethernet["ip"], "W5500 IP")
        eth_gateway = _ipv4(ethernet["gateway"], "W5500 网关")
        _ipv4(ethernet["dns"], "W5500 DNS")
        try:
            eth_network = ipaddress.IPv4Network((eth_ip, ethernet["subnet"]), strict=False)
        except ValueError as exc:
            raise ValueError("W5500 子网掩码无效") from exc
        if eth_gateway not in eth_network:
            raise ValueError("W5500 网关必须与 IP 位于同一网段")

    return config
