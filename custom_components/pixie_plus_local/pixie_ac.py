"""Transport-neutral application data for Pixie air conditioners."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

AC_MODES = {1: "cool", 2: "heat", 3: "dry", 4: "fan_only"}
AC_FAN_MODES = {0: "auto", 1: "low", 2: "medium", 3: "high"}
AC_MIN_TEMPERATURE = 17
AC_MAX_TEMPERATURE = 31
AC_ROOM_POLL_SECONDS = 60
AC_ROOM_MAX_AGE_SECONDS = 15 * 60


@dataclass(frozen=True)
class AcStatus:
    is_on: bool
    mode: str | None
    fan: str
    target_temperature: int | None


@dataclass(frozen=True)
class AcRoomReading:
    temperature: int | None
    received_at: float  # monotonic; never restored from a saved inventory


def decode_ac_status(record: Mapping[str, Any]) -> AcStatus | None:
    """Decode the same Y/Z state bytes from either record envelope."""
    y = record.get("value_byte", record.get("br_raw"))
    z = record.get("tail_flag", record.get("rssi_raw"))
    if not isinstance(y, int) or not isinstance(z, int):
        return None
    temperature = 10 + (y >> 4) + 16 * (z & 1)
    return AcStatus(
        bool(y & 1),
        AC_MODES.get((y >> 1) & 7),
        AC_FAN_MODES[(z >> 3) & 3],
        temperature if AC_MIN_TEMPERATURE <= temperature <= AC_MAX_TEMPERATURE else None,
    )


def ac_command(action: str, value: Any) -> tuple[bytes, bytes, int]:
    """Return opcode, application payload and TCP repeat for one AC request."""
    if action == "read_room" and value is None:
        return b"\xf9\x6b\x69", bytes(10), 1
    if action == "power" and isinstance(value, bool):
        selector, encoded = 1, int(value)
    elif action == "mode" and value in AC_MODES.values():
        selector = 2
        encoded = next(code for code, mode in AC_MODES.items() if mode == value)
    elif action == "temperature" and type(value) is int and AC_MIN_TEMPERATURE <= value <= AC_MAX_TEMPERATURE:
        selector, encoded = 3, value
    elif action == "fan" and value in AC_FAN_MODES.values():
        selector = 4
        encoded = next(code for code, fan in AC_FAN_MODES.items() if fan == value)
    else:
        raise ValueError(f"Unsupported AC {action} request: {value!r}")
    return b"\xc1\x69\x69", bytes((selector, 0, encoded, 0, 0, 0, 0x33, 1, 0, 0)), 0
