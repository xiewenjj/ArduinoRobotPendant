"""Lightweight 3D forward-kinematics helpers for the ArmTwin desktop twin.

The model is intentionally parameterized: dimensions and servo zero offsets
must be calibrated against the real mechanism before relying on the display.
"""
from __future__ import annotations

from math import cos, radians, sin
from typing import Iterable

Vector3 = tuple[float, float, float]


def forward_kinematics(
    joints: Iterable[float],
    *,
    base_height: float = 75.0,
    upper_arm: float = 145.0,
    forearm: float = 125.0,
    wrist_link: float = 75.0,
    gripper_length: float = 45.0,
) -> dict[str, object]:
    """Return key 3D points in millimetres for a 4-axis arm + gripper.

    Joint convention:
      0 base: yaw about Z, 90 degrees points along +X.
      1 shoulder: 0 degrees is horizontal, 90 is vertical-up.
      2 elbow: 90 degrees continues the shoulder line.
      3 wrist: 90 degrees continues the forearm line.
      4 gripper: 0 closed, 180 fully open (visual approximation only).
    """
    values = list(joints)
    if len(values) != 5:
        raise ValueError("Expected five joint values: base, shoulder, elbow, wrist, gripper")
    base, shoulder, elbow, wrist, gripper = [float(v) for v in values]
    yaw = radians(base - 90.0)
    a1 = radians(shoulder)
    a2 = radians(shoulder + elbow - 90.0)
    a3 = radians(shoulder + elbow + wrist - 180.0)

    def point_from(origin: Vector3, length: float, pitch: float) -> Vector3:
        radial = length * cos(pitch)
        return (
            origin[0] + radial * cos(yaw),
            origin[1] + radial * sin(yaw),
            origin[2] + length * sin(pitch),
        )

    base_top = (0.0, 0.0, base_height)
    shoulder_point = base_top
    elbow_point = point_from(shoulder_point, upper_arm, a1)
    wrist_point = point_from(elbow_point, forearm, a2)
    tool_point = point_from(wrist_point, wrist_link, a3)

    # Jaw spread is a visual proxy for the gripper servo command. It does not
    # imply measured opening width on the physical gripper.
    spread = 8.0 + max(0.0, min(180.0, gripper)) / 180.0 * 28.0
    jaw_forward = gripper_length * 0.72
    jaw1 = (
        tool_point[0] + jaw_forward * cos(yaw) - spread * sin(yaw),
        tool_point[1] + jaw_forward * sin(yaw) + spread * cos(yaw),
        tool_point[2],
    )
    jaw2 = (
        tool_point[0] + jaw_forward * cos(yaw) + spread * sin(yaw),
        tool_point[1] + jaw_forward * sin(yaw) - spread * cos(yaw),
        tool_point[2],
    )
    tip = (
        tool_point[0] + gripper_length * cos(yaw),
        tool_point[1] + gripper_length * sin(yaw),
        tool_point[2],
    )
    return {
        "base_top": base_top,
        "shoulder": shoulder_point,
        "elbow": elbow_point,
        "wrist": wrist_point,
        "tool": tool_point,
        "jaw1": jaw1,
        "jaw2": jaw2,
        "tip": tip,
        "joints": values,
    }


def lerp_angles(start: Iterable[float], end: Iterable[float], t: float) -> list[float]:
    """Linear interpolation helper used by tests and offline preview."""
    a, b = list(start), list(end)
    if len(a) != len(b):
        raise ValueError("start and end must have equal lengths")
    t = max(0.0, min(1.0, float(t)))
    return [x + (y - x) * t for x, y in zip(a, b)]
