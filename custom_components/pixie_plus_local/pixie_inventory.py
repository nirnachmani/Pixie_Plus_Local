#!/usr/bin/env python3
"""Pixie inventory model built from Home cloud payload.

This module intentionally does not use groups/scenes because HA manages those.
Runtime state is seeded from onlineList (cloud_seed) and later expected to be
updated from local hub TCP messages (hub_update).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
import json
import logging

from .pixie_ac import AcRoomReading, AcStatus, decode_ac_status
from .pixie_value_profiles import (
    DEFAULT_FAN_SPEED_COUNT,
    coerce_fan_speed_count,
    decode_color_runtime_hue_for_capabilities,
    decode_color_runtime_state_for_capabilities,
    decode_color_temp_runtime_state_for_capabilities,
    decode_contact_runtime_state,
    decode_gate_state_byte,
    decode_value_byte_for_capabilities,
    get_model_capabilities,
    hardware_list,
)


STATE_UNSET = object()
LOGGER = logging.getLogger(__name__)
VERSION_SOURCE_DEVICE_LIST = "device_list"
VERSION_SOURCE_BLE_ADVERTISEMENT = "ble_advertisement"


def online_value_is_online(value: Any) -> bool:
    """Return whether a cloud/GwData online value indicates the device is connected."""
    try:
        return int(value) > 0
    except (TypeError, ValueError):
        return False


def _normalize_optional_int(value: Any) -> Optional[int]:
    """Normalize optional numeric fields that may arrive as int-like strings."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return None
        try:
            return int(candidate)
        except ValueError:
            return None
    return None


def _normalize_optional_bool(value: Any) -> Optional[bool]:
    """Normalize optional bool fields from snapshots and runtime patches."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    if isinstance(value, str):
        candidate = value.strip().lower()
        if candidate in ("1", "true", "yes", "on"):
            return True
        if candidate in ("0", "false", "no", "off"):
            return False
    return None


def supports_outlet_runtime_config(capabilities: Any) -> bool:
    """Return whether normal outlet updates carry SP023/BTAM config bits."""
    return (
        getattr(capabilities, "switch_type", "") == "outlet"
        and bool(getattr(capabilities, "supports_multi_channel", False))
        and bool(getattr(capabilities, "supports_power_metering", False))
    )


def supports_plug_led_settings(capabilities: Any) -> bool:
    """Return whether ESS105/BT exposes socket/USB LED settings."""
    return (
        getattr(capabilities, "switch_type", "") == "outlet"
        and bool(getattr(capabilities, "supports_usb_subentity", False))
    )


def supports_sensor_advanced_settings(capabilities: Any) -> bool:
    """Return whether a sensor exposes LED/learn-threshold settings."""
    return bool(getattr(capabilities, "supports_sensor", False))


def supports_fan_sleep_switch(capabilities: Any, endpoint_key: str) -> bool:
    """Use the same sleep-switch capability rules for creation and cleanup."""
    if not (capabilities.is_fan and capabilities.supports_fan_sleep_config):
        return False
    if endpoint_key == "fan_sleep_timer":
        return capabilities.supports_fan_timer
    if endpoint_key == "fan_sleep_fade":
        return capabilities.supports_fan_fade
    return endpoint_key == "fan_sleep_enabled"


def derive_is_on_from_state(
    capabilities: "DeviceCapabilities",
    br: Optional[int],
    r: Optional[int],
    mode: Optional[int] = None,
    relay: Optional[int] = None,
    armed: Optional[bool] = None,
    contact_active: Optional[bool] = None,
    fan_speed: Optional[int] = None,
) -> Optional[bool]:
    """Derive an on/off state from the current runtime fields.

    The protocol does not expose a universal is_on field, so this mirrors the
    current model-family rules used elsewhere in the codebase.
    
    For sensor-capable devices (supports_sensor), relay directly indicates on/off state.
    """
    if capabilities.supports_cover or capabilities.supports_ac:
        return None

    if capabilities.is_fan and isinstance(fan_speed, int):
        return fan_speed > 0

    # Timer switch devices (e.g., 2113): br=0 means off, br>0 means on
    if capabilities.supports_timer and isinstance(br, int):
        return br > 0

    # Sensor controller devices (e.g., 3001) use relay field for on/off.
    if capabilities.supports_sensor and isinstance(relay, int):
        return relay != 0

    if capabilities.supports_contact_sensor:
        if armed is False:
            return None
        if isinstance(contact_active, bool):
            return contact_active
        return None

    if capabilities.supports_multi_channel or capabilities.supports_usb_subentity:
        if isinstance(r, int):
            return r != 0
        if isinstance(br, int):
            return br > 0
        return None

    if isinstance(br, int):
        return br > 0

    if isinstance(r, int) and (
        capabilities.supports_onoff
        or capabilities.supports_dimming
        or capabilities.supports_color
        or capabilities.supports_color_temp
        or capabilities.supports_effects
    ):
        return r != 0

    return None


def parse_gateway_id(bridge_name: Optional[str]) -> Optional[str]:
    """Extract the app-visible gateway id from a bridgeName value."""
    if not bridge_name:
        return None

    parts = str(bridge_name).split("_")
    if len(parts) < 3:
        return None

    candidate = parts[-2] if parts[-1] == "" else parts[-1]
    return candidate if candidate.isdigit() else None


@dataclass(frozen=True)
class GatewayIdentity:
    """Gateway identity derived from the gateway device list record."""

    gateway_mac: str
    model_no: str
    model_name: Optional[str]
    gateway_id: Optional[str]
    supports_local_inventory_53216: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gateway_mac": self.gateway_mac,
            "model_no": self.model_no,
            "model_name": self.model_name,
            "gateway_id": self.gateway_id,
            "supports_local_inventory_53216": self.supports_local_inventory_53216,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GatewayIdentity":
        model_no = str(data.get("model_no") or "")
        model_caps = get_model_capabilities(model_no)
        return cls(
            gateway_mac=str(data.get("gateway_mac") or ""),
            model_no=model_no,
            model_name=str(data.get("model_name")) if data.get("model_name") is not None else None,
            gateway_id=str(data.get("gateway_id")) if data.get("gateway_id") is not None else None,
            supports_local_inventory_53216=bool(
                data.get(
                    "supports_local_inventory_53216",
                    model_caps.get("supports_local_inventory_53216", True),
                )
            ),
        )


@dataclass
class RuntimeState:
    """Runtime state snapshot for a device."""

    online: Any = None
    presence: str = "offline"
    is_on: Optional[bool] = None
    ac_status: AcStatus | None = None
    ac_room_reading: AcRoomReading | None = None
    br: Optional[int] = None
    last_nonzero_br: Optional[int] = None
    cct: Optional[int] = None
    rgb: Optional[List[int]] = None
    effect: Optional[str] = None
    effect_speed: Optional[int] = None
    r: Optional[int] = None
    mode: Optional[int] = None
    relay: Optional[int] = None
    motion: Optional[bool] = None
    armed: Optional[bool] = None
    contact_active: Optional[bool] = None
    contact_momentary: bool = False
    timer_total_seconds: Optional[int] = None
    timer_remaining_seconds: Optional[int] = None
    last_timer_poll_at: Optional[float] = None
    last_timer_poll_requested_at: Optional[float] = None
    timer_needs_poll: bool = False
    local_timer_restart_at: Optional[float] = None
    fan_speed: Optional[int] = None
    last_fan_speed: Optional[int] = None
    fan_light_level: Optional[int] = None
    last_fan_light_level: Optional[int] = None
    fan_light_temperature: Optional[str] = None
    fan_direction: Optional[str] = None
    fan_timer_kind: str = "none"
    fan_sleep_enabled: Optional[bool] = None
    fan_sleep_duration_minutes: Optional[int] = None
    fan_sleep_fade: Optional[bool] = None
    fan_sleep_expected_result: Optional[int] = None
    left_power_w: Optional[float] = None
    right_power_w: Optional[float] = None
    left_energy_kwh: Optional[float] = None
    right_energy_kwh: Optional[float] = None
    left_current_a: Optional[float] = None
    right_current_a: Optional[float] = None
    voltage_v: Optional[float] = None
    last_power_meter_poll_at: Optional[float] = None
    hold_time_seconds: Optional[int] = None
    brightness_threshold: Optional[int] = None
    motion_sensitivity: Optional[int] = None
    learned_brightness_threshold_raw: Optional[int] = None
    sensor_led_indicator: Optional[bool] = None
    indicator_led_on: Optional[int] = None
    indicator_led_off: Optional[int] = None
    outlet_led_indicator: Optional[bool] = None
    outlet_all_device_control: Optional[bool] = None
    outlet_child_lock: Optional[bool] = None
    plug_socket_led_indicator: Optional[bool] = None
    plug_usb_led_indicator: Optional[bool] = None
    gate_signal_width_seconds: Optional[int] = None
    door1_state: Optional[int] = None
    door2_state: Optional[int] = None
    door1_decoded: Optional[Dict[str, Any]] = None
    door2_decoded: Optional[Dict[str, Any]] = None
    door1_motion_plan: Optional[Dict[str, Any]] = None
    door2_motion_plan: Optional[Dict[str, Any]] = None
    door1_open_duration_ms: Optional[int] = None
    door1_close_duration_ms: Optional[int] = None
    door1_extra1_duration_ms: Optional[int] = None
    door1_extra2_duration_ms: Optional[int] = None
    door2_open_duration_ms: Optional[int] = None
    door2_close_duration_ms: Optional[int] = None
    door2_extra1_duration_ms: Optional[int] = None
    door2_extra2_duration_ms: Optional[int] = None
    raw: Dict[str, Any] = field(default_factory=dict)
    last_source: str = "cloud_seed"
    last_updated_ms: Optional[int] = None
    local_ambiguous_blue_intent_until: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "online": self.online,
            "presence": self.presence,
            "is_on": self.is_on,
            "br": self.br,
            "last_nonzero_br": self.last_nonzero_br,
            "cct": self.cct,
            "rgb": self.rgb,
            "effect": self.effect,
            "effect_speed": self.effect_speed,
            "r": self.r,
            "mode": self.mode,
            "relay": self.relay,
            "motion": self.motion,
            "armed": self.armed,
            "contact_active": self.contact_active,
            "contact_momentary": self.contact_momentary,
            "timer_total_seconds": self.timer_total_seconds,
            "timer_remaining_seconds": self.timer_remaining_seconds,
            "last_timer_poll_at": self.last_timer_poll_at,
            "last_timer_poll_requested_at": self.last_timer_poll_requested_at,
            "timer_needs_poll": self.timer_needs_poll,
            "fan_speed": self.fan_speed,
            "last_fan_speed": self.last_fan_speed,
            "fan_light_level": self.fan_light_level,
            "last_fan_light_level": self.last_fan_light_level,
            "fan_light_temperature": self.fan_light_temperature,
            "fan_direction": self.fan_direction,
            "fan_timer_kind": self.fan_timer_kind,
            "fan_sleep_enabled": self.fan_sleep_enabled,
            "fan_sleep_duration_minutes": self.fan_sleep_duration_minutes,
            "fan_sleep_fade": self.fan_sleep_fade,
            "fan_sleep_expected_result": self.fan_sleep_expected_result,
            "hold_time_seconds": self.hold_time_seconds,
            "brightness_threshold": self.brightness_threshold,
            "motion_sensitivity": self.motion_sensitivity,
            "learned_brightness_threshold_raw": self.learned_brightness_threshold_raw,
            "sensor_led_indicator": self.sensor_led_indicator,
            "indicator_led_on": self.indicator_led_on,
            "indicator_led_off": self.indicator_led_off,
            "outlet_led_indicator": self.outlet_led_indicator,
            "outlet_all_device_control": self.outlet_all_device_control,
            "outlet_child_lock": self.outlet_child_lock,
            "plug_socket_led_indicator": self.plug_socket_led_indicator,
            "plug_usb_led_indicator": self.plug_usb_led_indicator,
            "gate_signal_width_seconds": self.gate_signal_width_seconds,
            "door1_state": self.door1_state,
            "door2_state": self.door2_state,
            "door1_decoded": self.door1_decoded,
            "door2_decoded": self.door2_decoded,
            "door1_motion_plan": self.door1_motion_plan,
            "door2_motion_plan": self.door2_motion_plan,
            "door1_open_duration_ms": self.door1_open_duration_ms,
            "door1_close_duration_ms": self.door1_close_duration_ms,
            "door1_extra1_duration_ms": self.door1_extra1_duration_ms,
            "door1_extra2_duration_ms": self.door1_extra2_duration_ms,
            "door2_open_duration_ms": self.door2_open_duration_ms,
            "door2_close_duration_ms": self.door2_close_duration_ms,
            "door2_extra1_duration_ms": self.door2_extra1_duration_ms,
            "door2_extra2_duration_ms": self.door2_extra2_duration_ms,
            "raw": self.raw,
            "last_source": self.last_source,
            "last_updated_ms": self.last_updated_ms,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RuntimeState":
        br_value = _normalize_optional_int(data.get("br"))
        remembered_br = _normalize_optional_int(data.get("last_nonzero_br"))
        if remembered_br is None and isinstance(br_value, int) and br_value > 0:
            remembered_br = br_value
        return cls(
            online=data.get("online"),
            presence=str(data.get("presence") or "offline"),
            is_on=data.get("is_on"),
            br=br_value,
            last_nonzero_br=remembered_br,
            cct=_normalize_optional_int(data.get("cct")),
            rgb=list(data.get("rgb")) if isinstance(data.get("rgb"), list) else None,
            effect=data.get("effect"),
            effect_speed=data.get("effect_speed"),
            r=_normalize_optional_int(data.get("r")),
            mode=_normalize_optional_int(data.get("mode")),
            relay=_normalize_optional_int(data.get("relay")),
            motion=data.get("motion"),
            armed=data.get("armed"),
            contact_active=data.get("contact_active"),
            contact_momentary=bool(data.get("contact_momentary", False)),
            timer_total_seconds=_normalize_optional_int(data.get("timer_total_seconds")),
            timer_remaining_seconds=_normalize_optional_int(data.get("timer_remaining_seconds")),
            last_timer_poll_at=data.get("last_timer_poll_at"),
            last_timer_poll_requested_at=data.get("last_timer_poll_requested_at"),
            timer_needs_poll=bool(data.get("timer_needs_poll", False)),
            fan_speed=_normalize_optional_int(data.get("fan_speed")),
            last_fan_speed=_normalize_optional_int(data.get("last_fan_speed")),
            fan_light_level=_normalize_optional_int(data.get("fan_light_level")),
            last_fan_light_level=_normalize_optional_int(data.get("last_fan_light_level")),
            fan_light_temperature=str(data.get("fan_light_temperature")) if data.get("fan_light_temperature") in {"warm", "white", "daylight"} else None,
            fan_direction=str(data.get("fan_direction")) if data.get("fan_direction") in {"summer", "winter"} else None,
            fan_timer_kind=str(data.get("fan_timer_kind") or "none"),
            fan_sleep_enabled=_normalize_optional_bool(data.get("fan_sleep_enabled")),
            fan_sleep_duration_minutes=_normalize_optional_int(data.get("fan_sleep_duration_minutes")),
            fan_sleep_fade=_normalize_optional_bool(data.get("fan_sleep_fade")),
            fan_sleep_expected_result=_normalize_optional_int(data.get("fan_sleep_expected_result")),
            hold_time_seconds=_normalize_optional_int(data.get("hold_time_seconds")),
            brightness_threshold=_normalize_optional_int(data.get("brightness_threshold")),
            motion_sensitivity=_normalize_optional_int(data.get("motion_sensitivity")),
            learned_brightness_threshold_raw=_normalize_optional_int(data.get("learned_brightness_threshold_raw")),
            sensor_led_indicator=_normalize_optional_bool(data.get("sensor_led_indicator")),
            indicator_led_on=_normalize_optional_int(data.get("indicator_led_on")),
            indicator_led_off=_normalize_optional_int(data.get("indicator_led_off")),
            outlet_led_indicator=_normalize_optional_bool(data.get("outlet_led_indicator")),
            outlet_all_device_control=_normalize_optional_bool(data.get("outlet_all_device_control")),
            outlet_child_lock=_normalize_optional_bool(data.get("outlet_child_lock")),
            plug_socket_led_indicator=_normalize_optional_bool(data.get("plug_socket_led_indicator")),
            plug_usb_led_indicator=_normalize_optional_bool(data.get("plug_usb_led_indicator")),
            gate_signal_width_seconds=_normalize_optional_int(data.get("gate_signal_width_seconds")),
            door1_state=_normalize_optional_int(data.get("door1_state")),
            door2_state=_normalize_optional_int(data.get("door2_state")),
            door1_decoded=dict(data.get("door1_decoded") or {}) or None,
            door2_decoded=dict(data.get("door2_decoded") or {}) or None,
            door1_motion_plan=dict(data.get("door1_motion_plan") or {}) or None,
            door2_motion_plan=dict(data.get("door2_motion_plan") or {}) or None,
            door1_open_duration_ms=_normalize_optional_int(data.get("door1_open_duration_ms")),
            door1_close_duration_ms=_normalize_optional_int(data.get("door1_close_duration_ms")),
            door1_extra1_duration_ms=_normalize_optional_int(data.get("door1_extra1_duration_ms")),
            door1_extra2_duration_ms=_normalize_optional_int(data.get("door1_extra2_duration_ms")),
            door2_open_duration_ms=_normalize_optional_int(data.get("door2_open_duration_ms")),
            door2_close_duration_ms=_normalize_optional_int(data.get("door2_close_duration_ms")),
            door2_extra1_duration_ms=_normalize_optional_int(data.get("door2_extra1_duration_ms")),
            door2_extra2_duration_ms=_normalize_optional_int(data.get("door2_extra2_duration_ms")),
            raw=dict(data.get("raw") or {}),
            last_source=str(data.get("last_source") or "snapshot"),
            last_updated_ms=data.get("last_updated_ms"),
        )


@dataclass
class DeviceStateStore:
    """Live runtime state keyed separately from static device metadata."""

    states_by_id: Dict[int, RuntimeState] = field(default_factory=dict)

    def bind(self, device_id: int, runtime_state: RuntimeState) -> RuntimeState:
        self.states_by_id[int(device_id)] = runtime_state
        return runtime_state

    def get(self, device_id: int) -> Optional[RuntimeState]:
        return self.states_by_id.get(int(device_id))

    def apply_device_update(
        self,
        devices_by_id: Dict[int, "DeviceRecord"],
        device_id: int,
        *,
        source: str,
        online: Any = STATE_UNSET,
        presence: Any = STATE_UNSET,
        ac_status: AcStatus | None = None,
        ac_room_reading: AcRoomReading | None = None,
        br: Any = STATE_UNSET,
        cct: Any = STATE_UNSET,
        rgb: Any = STATE_UNSET,
        effect: Any = STATE_UNSET,
        effect_speed: Any = STATE_UNSET,
        r: Any = STATE_UNSET,
        mode: Any = STATE_UNSET,
        relay: Any = STATE_UNSET,
        motion: Any = STATE_UNSET,
        armed: Any = STATE_UNSET,
        contact_active: Any = STATE_UNSET,
        contact_momentary: Any = STATE_UNSET,
        timer_total_seconds: Any = STATE_UNSET,
        timer_remaining_seconds: Any = STATE_UNSET,
        last_timer_poll_at: Any = STATE_UNSET,
        last_timer_poll_requested_at: Any = STATE_UNSET,
        timer_needs_poll: Any = STATE_UNSET,
        fan_speed: Any = STATE_UNSET,
        fan_light_level: Any = STATE_UNSET,
        fan_light_temperature: Any = STATE_UNSET,
        fan_direction: Any = STATE_UNSET,
        fan_timer_kind: Any = STATE_UNSET,
        fan_sleep_enabled: Any = STATE_UNSET,
        fan_sleep_duration_minutes: Any = STATE_UNSET,
        fan_sleep_fade: Any = STATE_UNSET,
        fan_sleep_expected_result: Any = STATE_UNSET,
        left_power_w: Any = STATE_UNSET,
        right_power_w: Any = STATE_UNSET,
        left_energy_kwh: Any = STATE_UNSET,
        right_energy_kwh: Any = STATE_UNSET,
        left_current_a: Any = STATE_UNSET,
        right_current_a: Any = STATE_UNSET,
        voltage_v: Any = STATE_UNSET,
        last_power_meter_poll_at: Any = STATE_UNSET,
        hold_time_seconds: Any = STATE_UNSET,
        brightness_threshold: Any = STATE_UNSET,
        motion_sensitivity: Any = STATE_UNSET,
        learned_brightness_threshold_raw: Any = STATE_UNSET,
        sensor_led_indicator: Any = STATE_UNSET,
        indicator_led_on: Any = STATE_UNSET,
        indicator_led_off: Any = STATE_UNSET,
        outlet_led_indicator: Any = STATE_UNSET,
        outlet_all_device_control: Any = STATE_UNSET,
        outlet_child_lock: Any = STATE_UNSET,
        plug_socket_led_indicator: Any = STATE_UNSET,
        plug_usb_led_indicator: Any = STATE_UNSET,
        gate_signal_width_seconds: Any = STATE_UNSET,
        door1_state: Any = STATE_UNSET,
        door2_state: Any = STATE_UNSET,
        door1_decoded: Any = STATE_UNSET,
        door2_decoded: Any = STATE_UNSET,
        door1_motion_plan: Any = STATE_UNSET,
        door2_motion_plan: Any = STATE_UNSET,
        door1_open_duration_ms: Any = STATE_UNSET,
        door1_close_duration_ms: Any = STATE_UNSET,
        door1_extra1_duration_ms: Any = STATE_UNSET,
        door1_extra2_duration_ms: Any = STATE_UNSET,
        door2_open_duration_ms: Any = STATE_UNSET,
        door2_close_duration_ms: Any = STATE_UNSET,
        door2_extra1_duration_ms: Any = STATE_UNSET,
        door2_extra2_duration_ms: Any = STATE_UNSET,
        raw: Any = STATE_UNSET,
        updated_ms: Optional[int] = None,
    ) -> Optional[RuntimeState]:
        """Apply a normalized runtime patch to one device state object."""
        device_id = int(device_id)
        inv_rec = devices_by_id.get(device_id)
        runtime = self.get(device_id)
        if not inv_rec or runtime is None:
            return None

        if online is not STATE_UNSET:
            runtime.online = online
        if presence is not STATE_UNSET:
            runtime.presence = presence
        elif online is not STATE_UNSET:
            runtime.presence = "online" if online_value_is_online(online) else "offline"

        if br is not STATE_UNSET:
            runtime.br = _normalize_optional_int(br)
            if isinstance(runtime.br, int) and runtime.br > 0:
                runtime.last_nonzero_br = runtime.br
        if cct is not STATE_UNSET:
            runtime.cct = _normalize_optional_int(cct)
        if rgb is not STATE_UNSET:
            runtime.rgb = list(rgb) if isinstance(rgb, list) else rgb
        if effect is not STATE_UNSET:
            runtime.effect = effect
        if effect_speed is not STATE_UNSET:
            runtime.effect_speed = effect_speed
        if r is not STATE_UNSET:
            runtime.r = _normalize_optional_int(r)
        if mode is not STATE_UNSET:
            runtime.mode = _normalize_optional_int(mode)
        if relay is not STATE_UNSET:
            runtime.relay = _normalize_optional_int(relay)
        if motion is not STATE_UNSET:
            runtime.motion = motion
        if armed is not STATE_UNSET:
            runtime.armed = None if armed is None else bool(armed)
        if contact_active is not STATE_UNSET:
            runtime.contact_active = None if contact_active is None else bool(contact_active)
        if contact_momentary is not STATE_UNSET:
            runtime.contact_momentary = bool(contact_momentary)
        if timer_total_seconds is not STATE_UNSET:
            runtime.timer_total_seconds = _normalize_optional_int(timer_total_seconds)
        if timer_remaining_seconds is not STATE_UNSET:
            runtime.timer_remaining_seconds = _normalize_optional_int(timer_remaining_seconds)
        if last_timer_poll_at is not STATE_UNSET:
            runtime.last_timer_poll_at = last_timer_poll_at
        if last_timer_poll_requested_at is not STATE_UNSET:
            runtime.last_timer_poll_requested_at = last_timer_poll_requested_at
        if timer_needs_poll is not STATE_UNSET:
            runtime.timer_needs_poll = bool(timer_needs_poll)
        if fan_speed is not STATE_UNSET:
            runtime.fan_speed = _normalize_optional_int(fan_speed)
            if isinstance(runtime.fan_speed, int) and runtime.fan_speed > 0:
                runtime.last_fan_speed = runtime.fan_speed
        if fan_light_level is not STATE_UNSET:
            runtime.fan_light_level = _normalize_optional_int(fan_light_level)
            if isinstance(runtime.fan_light_level, int) and runtime.fan_light_level > 0:
                runtime.last_fan_light_level = runtime.fan_light_level
        if fan_light_temperature is not STATE_UNSET:
            runtime.fan_light_temperature = str(fan_light_temperature) if fan_light_temperature in {"warm", "white", "daylight"} else None
        if fan_direction is not STATE_UNSET:
            runtime.fan_direction = str(fan_direction) if fan_direction in {"summer", "winter"} else None
        if fan_timer_kind is not STATE_UNSET:
            runtime.fan_timer_kind = str(fan_timer_kind) if fan_timer_kind in {"none", "sleep"} else "none"
        if fan_sleep_enabled is not STATE_UNSET:
            runtime.fan_sleep_enabled = _normalize_optional_bool(fan_sleep_enabled)
        if fan_sleep_duration_minutes is not STATE_UNSET:
            runtime.fan_sleep_duration_minutes = _normalize_optional_int(fan_sleep_duration_minutes)
        if fan_sleep_fade is not STATE_UNSET:
            runtime.fan_sleep_fade = _normalize_optional_bool(fan_sleep_fade)
        if fan_sleep_expected_result is not STATE_UNSET:
            runtime.fan_sleep_expected_result = _normalize_optional_int(fan_sleep_expected_result)
        if left_power_w is not STATE_UNSET:
            runtime.left_power_w = None if left_power_w is None else float(left_power_w)
        if right_power_w is not STATE_UNSET:
            runtime.right_power_w = None if right_power_w is None else float(right_power_w)
        if left_energy_kwh is not STATE_UNSET:
            runtime.left_energy_kwh = None if left_energy_kwh is None else float(left_energy_kwh)
        if right_energy_kwh is not STATE_UNSET:
            runtime.right_energy_kwh = None if right_energy_kwh is None else float(right_energy_kwh)
        if left_current_a is not STATE_UNSET:
            runtime.left_current_a = None if left_current_a is None else float(left_current_a)
        if right_current_a is not STATE_UNSET:
            runtime.right_current_a = None if right_current_a is None else float(right_current_a)
        if voltage_v is not STATE_UNSET:
            runtime.voltage_v = None if voltage_v is None else float(voltage_v)
        if last_power_meter_poll_at is not STATE_UNSET:
            runtime.last_power_meter_poll_at = last_power_meter_poll_at
        if hold_time_seconds is not STATE_UNSET:
            runtime.hold_time_seconds = _normalize_optional_int(hold_time_seconds)
        if brightness_threshold is not STATE_UNSET:
            runtime.brightness_threshold = _normalize_optional_int(brightness_threshold)
        if motion_sensitivity is not STATE_UNSET:
            runtime.motion_sensitivity = _normalize_optional_int(motion_sensitivity)
        if learned_brightness_threshold_raw is not STATE_UNSET:
            runtime.learned_brightness_threshold_raw = _normalize_optional_int(learned_brightness_threshold_raw)
        if sensor_led_indicator is not STATE_UNSET:
            runtime.sensor_led_indicator = _normalize_optional_bool(sensor_led_indicator)
        if indicator_led_on is not STATE_UNSET:
            runtime.indicator_led_on = _normalize_optional_int(indicator_led_on)
        if indicator_led_off is not STATE_UNSET:
            runtime.indicator_led_off = _normalize_optional_int(indicator_led_off)
        if outlet_led_indicator is not STATE_UNSET:
            runtime.outlet_led_indicator = _normalize_optional_bool(outlet_led_indicator)
        if outlet_all_device_control is not STATE_UNSET:
            runtime.outlet_all_device_control = _normalize_optional_bool(outlet_all_device_control)
        if outlet_child_lock is not STATE_UNSET:
            runtime.outlet_child_lock = _normalize_optional_bool(outlet_child_lock)
        if plug_socket_led_indicator is not STATE_UNSET:
            runtime.plug_socket_led_indicator = _normalize_optional_bool(plug_socket_led_indicator)
        if plug_usb_led_indicator is not STATE_UNSET:
            runtime.plug_usb_led_indicator = _normalize_optional_bool(plug_usb_led_indicator)
        if gate_signal_width_seconds is not STATE_UNSET:
            runtime.gate_signal_width_seconds = _normalize_optional_int(gate_signal_width_seconds)
        if door1_state is not STATE_UNSET:
            runtime.door1_state = _normalize_optional_int(door1_state)
        if door2_state is not STATE_UNSET:
            runtime.door2_state = _normalize_optional_int(door2_state)
        if door1_decoded is not STATE_UNSET:
            runtime.door1_decoded = dict(door1_decoded) if isinstance(door1_decoded, dict) else None
        if door2_decoded is not STATE_UNSET:
            runtime.door2_decoded = dict(door2_decoded) if isinstance(door2_decoded, dict) else None
        if door1_motion_plan is not STATE_UNSET:
            runtime.door1_motion_plan = dict(door1_motion_plan) if isinstance(door1_motion_plan, dict) else None
        if door2_motion_plan is not STATE_UNSET:
            runtime.door2_motion_plan = dict(door2_motion_plan) if isinstance(door2_motion_plan, dict) else None
        if door1_open_duration_ms is not STATE_UNSET:
            runtime.door1_open_duration_ms = _normalize_optional_int(door1_open_duration_ms)
        if door1_close_duration_ms is not STATE_UNSET:
            runtime.door1_close_duration_ms = _normalize_optional_int(door1_close_duration_ms)
        if door1_extra1_duration_ms is not STATE_UNSET:
            runtime.door1_extra1_duration_ms = _normalize_optional_int(door1_extra1_duration_ms)
        if door1_extra2_duration_ms is not STATE_UNSET:
            runtime.door1_extra2_duration_ms = _normalize_optional_int(door1_extra2_duration_ms)
        if door2_open_duration_ms is not STATE_UNSET:
            runtime.door2_open_duration_ms = _normalize_optional_int(door2_open_duration_ms)
        if door2_close_duration_ms is not STATE_UNSET:
            runtime.door2_close_duration_ms = _normalize_optional_int(door2_close_duration_ms)
        if door2_extra1_duration_ms is not STATE_UNSET:
            runtime.door2_extra1_duration_ms = _normalize_optional_int(door2_extra1_duration_ms)
        if door2_extra2_duration_ms is not STATE_UNSET:
            runtime.door2_extra2_duration_ms = _normalize_optional_int(door2_extra2_duration_ms)
        if raw is not STATE_UNSET:
            runtime.raw = raw

        if inv_rec.capabilities.supports_ac:
            if ac_status is not None:
                runtime.ac_status = ac_status
                runtime.is_on = ac_status.is_on
            if ac_room_reading is not None:
                runtime.ac_room_reading = ac_room_reading
        else:
            runtime.is_on = derive_is_on_from_state(
                inv_rec.capabilities,
                runtime.br,
                runtime.r,
                runtime.mode,
                runtime.relay,
                runtime.armed,
                runtime.contact_active,
                runtime.fan_speed,
            )
        runtime.last_source = source
        runtime.last_updated_ms = updated_ms if updated_ms is not None else int(datetime.now().timestamp() * 1000)
        return runtime

    def apply_gwdata_bulk(
        self,
        devices_by_id: Dict[int, "DeviceRecord"],
        records: List[Dict[str, Any]],
        source: str,
        *,
        full_snapshot: bool = False,
    ) -> int:
        """Apply GwData bulk records to runtime state for all known devices."""
        if not records:
            return 0

        applied = 0
        present_ids = set()
        now_ms = int(datetime.now().timestamp() * 1000)

        for rec_data in records:
            try:
                dev_id = int(rec_data.get("id"))
            except Exception:
                continue

            inv_rec = devices_by_id.get(dev_id)
            if not inv_rec or self.get(dev_id) is None:
                continue

            present_ids.add(dev_id)
            online_value = rec_data.get("online")
            if inv_rec.capabilities.supports_ac:
                if self.apply_device_update(
                    devices_by_id, dev_id, source=source, online=online_value, updated_ms=now_ms,
                    ac_status=decode_ac_status(rec_data) if online_value_is_online(online_value) else None,
                ) is not None:
                    applied += 1
                continue
            update_br = STATE_UNSET
            update_cct = STATE_UNSET
            update_rgb = STATE_UNSET
            update_effect = STATE_UNSET
            update_r = STATE_UNSET
            update_mode = STATE_UNSET
            update_relay = STATE_UNSET
            update_motion = STATE_UNSET
            update_armed = STATE_UNSET
            update_contact_active = STATE_UNSET
            update_contact_momentary = STATE_UNSET
            update_door1 = STATE_UNSET
            update_door2 = STATE_UNSET
            update_door1_decoded = STATE_UNSET
            update_door2_decoded = STATE_UNSET
            update_outlet_led_indicator = STATE_UNSET
            update_outlet_all_device_control = STATE_UNSET
            update_outlet_child_lock = STATE_UNSET
            update_plug_socket_led_indicator = STATE_UNSET
            update_plug_usb_led_indicator = STATE_UNSET
            update_fan_speed = STATE_UNSET
            update_fan_light_level = STATE_UNSET
            update_fan_light_temperature = STATE_UNSET
            update_fan_direction = STATE_UNSET
            update_fan_sleep_enabled = STATE_UNSET
            update_fan_timer_kind = STATE_UNSET

            # Handle mode/relay for sensor-capable devices.
            mode_val = rec_data.get("mode")
            if _normalize_optional_int(mode_val) is not None:
                update_mode = mode_val

            relay_val = rec_data.get("relay")
            if _normalize_optional_int(relay_val) is not None:
                update_relay = relay_val

            br_obj = rec_data.get("br")
            if isinstance(br_obj, dict):
                if inv_rec.capabilities.is_fan:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    tail = _normalize_optional_int(rec_data.get("rssi_raw"))
                    if isinstance(raw_value, int) and isinstance(tail, int):
                        update_fan_speed = (raw_value >> 4) & 0x0F
                        update_fan_light_level = raw_value & 0x0F
                        update_fan_light_temperature = "daylight" if tail & 0x08 else "warm" if tail & 0x10 else "white"
                        update_fan_direction = "winter" if tail & 0x01 else "summer"
                        update_fan_sleep_enabled = bool(tail & 0x40)
                        update_fan_timer_kind = "sleep" if tail & 0x04 else "none"
                        LOGGER.debug(
                            "Fan bulk runtime update: dev_id=%s value=0x%02x tail=0x%02x speed=%s light=%s timer=%s",
                            dev_id, raw_value, tail, update_fan_speed, update_fan_light_level, update_fan_timer_kind,
                        )
                elif inv_rec.capabilities.supports_sensor:
                    raw_value = br_obj.get("raw")
                    if isinstance(raw_value, int):
                        interpreted = decode_value_byte_for_capabilities(inv_rec.capabilities, raw_value)
                        if interpreted.get("mode") == "sensor_controller":
                            mode_value = interpreted.get("mode_value")
                            relay_on = interpreted.get("relay_on")
                            motion = interpreted.get("motion")

                            if update_mode is STATE_UNSET and isinstance(mode_value, int):
                                update_mode = mode_value
                            if update_relay is STATE_UNSET and isinstance(relay_on, bool):
                                update_relay = 1 if relay_on else 0
                            if isinstance(relay_on, bool):
                                update_br = 100 if relay_on else 0
                            if isinstance(motion, bool):
                                update_motion = motion
                elif inv_rec.capabilities.supports_contact_sensor:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    rssi_raw = _normalize_optional_int(rec_data.get("rssi_raw"))
                    if isinstance(raw_value, int) and isinstance(rssi_raw, int):
                        prev_armed = None
                        prev_source = None
                        current_runtime = self.get(dev_id)
                        if current_runtime is not None:
                            prev_armed = current_runtime.armed
                            prev_source = current_runtime.last_source
                        decoded_contact = decode_contact_runtime_state(
                            inv_rec.capabilities,
                            raw_value,
                            rssi_raw,
                            prev_armed=prev_armed,
                            prev_source=prev_source,
                            allow_pulse=False,
                        )
                        if "armed" in decoded_contact:
                            update_armed = decoded_contact.get("armed")
                        if "contact_active" in decoded_contact:
                            update_contact_active = decoded_contact.get("contact_active")
                        update_contact_momentary = bool(decoded_contact.get("pulse_event"))
                elif inv_rec.capabilities.supports_gate:
                    # Gate repurposes br=door1_state. Two-door models also use rssi_raw as door2_state.
                    update_door1 = _normalize_optional_int(br_obj.get("raw"))
                    if isinstance(update_door1, int):
                        update_door1_decoded = decode_gate_state_byte(0, update_door1, inv_rec.capabilities)
                        if not update_door1_decoded.get("known"):
                            LOGGER.debug(
                                "Gate unknown GwData byte: dev_id=%s door=1 raw=0x%02x source=%s",
                                dev_id,
                                update_door1,
                                source,
                            )
                    rssi_raw = rec_data.get("rssi_raw")
                    if inv_rec.capabilities.gate_doors >= 2 and rssi_raw is not None:
                        update_door2 = _normalize_optional_int(rssi_raw)
                        if isinstance(update_door2, int):
                            update_door2_decoded = decode_gate_state_byte(1, update_door2, inv_rec.capabilities)
                            if not update_door2_decoded.get("known"):
                                LOGGER.debug(
                                    "Gate unknown GwData byte: dev_id=%s door=2 raw=0x%02x source=%s",
                                    dev_id,
                                    update_door2,
                                    source,
                                )
                elif inv_rec.capabilities.supports_timer:
                    pct = br_obj.get("pct")
                    if isinstance(pct, int):
                        # Bulk br for timer: 0=off, 1=timer, 2=override
                        update_br = 100 if pct > 0 else 0
                        if pct == 1:
                            update_mode = 1
                        elif pct == 2:
                            update_mode = 2
                elif inv_rec.capabilities.combined_runtime_encoding:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    rssi_raw = _normalize_optional_int(rec_data.get("rssi_raw"))
                    if isinstance(raw_value, int) and isinstance(rssi_raw, int):
                        decoded_color = decode_color_runtime_state_for_capabilities(
                            inv_rec.capabilities,
                            raw_value,
                            rssi_raw,
                        )
                        brightness = decoded_color.get("brightness_0_100")
                        if isinstance(brightness, int):
                            update_br = brightness
                        if decoded_color.get("mode") == "tunable_white":
                            cct = decoded_color.get("cct")
                            if isinstance(cct, int):
                                update_cct = cct
                            update_effect = None
                        else:
                            update_cct = None
                            if "effect" in decoded_color:
                                update_effect = decoded_color.get("effect")
                            if decoded_color.get("effect") is None and isinstance(decoded_color.get("rgb"), list):
                                update_rgb = [int(channel) for channel in decoded_color["rgb"]]
                elif inv_rec.capabilities.supports_color_temp:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    rssi_raw = _normalize_optional_int(rec_data.get("rssi_raw"))
                    if isinstance(raw_value, int) and isinstance(rssi_raw, int):
                        decoded_temp = decode_color_temp_runtime_state_for_capabilities(
                            inv_rec.capabilities,
                            raw_value,
                            rssi_raw,
                        )
                        brightness = decoded_temp.get("brightness_0_100")
                        if isinstance(brightness, int):
                            update_br = brightness
                        cct = decoded_temp.get("cct")
                        if isinstance(cct, int):
                            update_cct = cct
                elif inv_rec.capabilities.color_runtime_encoding:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    rssi_raw = _normalize_optional_int(rec_data.get("rssi_raw"))
                    if isinstance(raw_value, int) and isinstance(rssi_raw, int):
                        decoded_color = decode_color_runtime_state_for_capabilities(
                            inv_rec.capabilities,
                            raw_value,
                            rssi_raw,
                        )
                        brightness = decoded_color.get("brightness_0_100")
                        if isinstance(brightness, int):
                            update_br = brightness
                        if "effect" in decoded_color:
                            update_effect = decoded_color.get("effect")
                        if decoded_color.get("effect") is None and isinstance(decoded_color.get("rgb"), list):
                            update_rgb = [int(channel) for channel in decoded_color["rgb"]]
                elif inv_rec.capabilities.supports_usb_subentity:
                    raw_value = _normalize_optional_int(br_obj.get("raw"))
                    if isinstance(raw_value, int):
                        main_relay_on = bool(raw_value & 0x01)
                        usb_on = bool(raw_value & 0x02)
                        update_r = (1 if main_relay_on else 0) | (2 if usb_on else 0)
                        update_br = 100 if main_relay_on else 0
                        if supports_plug_led_settings(inv_rec.capabilities):
                            update_outlet_all_device_control = bool(raw_value & 0x08)
                elif br_obj.get("type") == "single":
                    pct = br_obj.get("pct")
                    if isinstance(pct, int):
                        update_br = max(0, min(100, int(pct)))
                elif br_obj.get("type") == "multi":
                    left_on = bool(br_obj.get("ch1"))
                    right_on = bool(br_obj.get("ch2"))
                    if left_on and right_on:
                        update_r = 3
                    elif left_on:
                        update_r = 1
                    elif right_on:
                        update_r = 2
                    else:
                        update_r = 0

                    if supports_outlet_runtime_config(inv_rec.capabilities):
                        raw_value = _normalize_optional_int(br_obj.get("raw"))
                        tail_value = _normalize_optional_int(rec_data.get("rssi_raw"))
                        if isinstance(raw_value, int):
                            update_outlet_led_indicator = bool(raw_value & 0x10)
                        if isinstance(tail_value, int):
                            update_outlet_all_device_control = bool(tail_value & 0x01)
                            update_outlet_child_lock = bool(tail_value & 0x02)

            runtime = self.apply_device_update(
                devices_by_id,
                dev_id,
                source=source,
                online=online_value,
                br=update_br,
                cct=update_cct,
                rgb=update_rgb,
                effect=update_effect,
                r=update_r,
                mode=update_mode,
                relay=update_relay,
                motion=update_motion,
                armed=update_armed,
                contact_active=update_contact_active,
                contact_momentary=update_contact_momentary,
                door1_state=update_door1,
                door2_state=update_door2,
                door1_decoded=update_door1_decoded,
                door2_decoded=update_door2_decoded,
                outlet_led_indicator=update_outlet_led_indicator,
                outlet_all_device_control=update_outlet_all_device_control,
                outlet_child_lock=update_outlet_child_lock,
                plug_socket_led_indicator=update_plug_socket_led_indicator,
                plug_usb_led_indicator=update_plug_usb_led_indicator,
                fan_speed=update_fan_speed,
                fan_light_level=update_fan_light_level,
                fan_light_temperature=update_fan_light_temperature,
                fan_direction=update_fan_direction,
                fan_sleep_enabled=update_fan_sleep_enabled,
                fan_timer_kind=update_fan_timer_kind,
                updated_ms=now_ms,
            )
            if runtime is None:
                continue
            applied += 1

        if full_snapshot:
            for inv_id, inv_rec in devices_by_id.items():
                if inv_id not in present_ids:
                    runtime = self.apply_device_update(
                        devices_by_id,
                        inv_id,
                        source=source,
                        online=0,
                        presence="offline",
                        updated_ms=now_ms,
                    )
                    if runtime is None:
                        continue

        return applied


@dataclass
class DeviceCapabilities:
    """Capability profile derived from device type range and record flags.

    Rules (reverse-engineered from the app's native Java layer):
    - is_light           : expose the primary endpoint as a HA light
    - is_switch          : expose the primary endpoint as a HA switch
    - supports_dimming  : model supports a brightness payload/state
    - supports_color    : model supports RGB payload/state
    - supports_effects  : model supports named effect commands/state
    - supports_multi_channel : device record has both 'left_name' and
                          'right_name' fields (only dual-output devices do)
    - supports_cover    : expose as a cover/gate-style controller
    - supports_usb_subentity : expose a separate USB endpoint
    """

    is_gateway: bool = False
    supports_local_inventory_53216: bool = True
    is_light: bool = False
    is_switch: bool = False
    switch_type: str = ""
    supports_onoff: bool = True
    supports_dimming: bool = False
    supports_color: bool = False
    color_runtime_encoding: str = ""
    color_runtime_white_preferred_tail: int = -1
    supports_color_temp: bool = False
    color_temp_runtime_encoding: str = ""
    combined_runtime_encoding: str = ""
    color_temp_min_kelvin: int = 0
    color_temp_max_kelvin: int = 0
    color_temp_cct_min: int = 0
    color_temp_cct_max: int = 255
    supports_effects: bool = False
    effect_command_encoding: str = ""
    effect_names: List[str] = field(default_factory=list)
    supports_multi_channel: bool = False
    supports_power_metering: bool = False
    supports_usb_subentity: bool = False
    supports_cover: bool = False
    cover_type: str = ""
    supports_sensor: bool = False
    supports_contact_sensor: bool = False
    contact_sensor_type: str = ""
    supports_motion_sensor: bool = False
    supports_photocell_sensor: bool = False
    supports_timer: bool = False
    is_fan: bool = False
    supports_ac: bool = False
    fan_speed_count: int = DEFAULT_FAN_SPEED_COUNT
    supports_fan_light: bool = False
    supports_fan_timer: bool = False
    supports_fan_sleep_config: bool = False
    supports_fan_fade: bool = False
    supports_fan_expected_result: bool = False
    fan_light_color_temp_kelvin: Dict[str, int] = field(default_factory=dict)
    supports_switch_indicator_led: bool = False
    timer_modes: List[str] = field(default_factory=list)
    supports_hold_time: bool = False
    supports_brightness_threshold: bool = False
    brightness_threshold_options: List[str] = field(default_factory=list)
    supports_motion_sensitivity: bool = False
    motion_sensitivity_options: List[str] = field(default_factory=list)
    supports_gate: bool = False
    gate_doors: int = 0
    post_add_mode_selection: Dict[str, Any] = field(default_factory=dict)
    capability_hints: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_gateway": self.is_gateway,
            "supports_local_inventory_53216": self.supports_local_inventory_53216,
            "is_light": self.is_light,
            "is_switch": self.is_switch,
            "switch_type": self.switch_type,
            "supports_onoff": self.supports_onoff,
            "supports_dimming": self.supports_dimming,
            "supports_color": self.supports_color,
            "color_runtime_encoding": self.color_runtime_encoding,
            "color_runtime_white_preferred_tail": self.color_runtime_white_preferred_tail,
            "supports_color_temp": self.supports_color_temp,
            "color_temp_runtime_encoding": self.color_temp_runtime_encoding,
            "combined_runtime_encoding": self.combined_runtime_encoding,
            "color_temp_min_kelvin": self.color_temp_min_kelvin,
            "color_temp_max_kelvin": self.color_temp_max_kelvin,
            "color_temp_cct_min": self.color_temp_cct_min,
            "color_temp_cct_max": self.color_temp_cct_max,
            "supports_effects": self.supports_effects,
            "effect_command_encoding": self.effect_command_encoding,
            "effect_names": list(self.effect_names),
            "supports_multi_channel": self.supports_multi_channel,
            "supports_power_metering": self.supports_power_metering,
            "supports_usb_subentity": self.supports_usb_subentity,
            "supports_cover": self.supports_cover,
            "cover_type": self.cover_type,
            "supports_sensor": self.supports_sensor,
            "supports_contact_sensor": self.supports_contact_sensor,
            "contact_sensor_type": self.contact_sensor_type,
            "supports_motion_sensor": self.supports_motion_sensor,
            "supports_photocell_sensor": self.supports_photocell_sensor,
            "supports_timer": self.supports_timer,
            "is_fan": self.is_fan,
            "supports_ac": self.supports_ac,
            "fan_speed_count": self.fan_speed_count,
            "supports_fan_light": self.supports_fan_light,
            "supports_fan_timer": self.supports_fan_timer,
            "supports_fan_sleep_config": self.supports_fan_sleep_config,
            "supports_fan_fade": self.supports_fan_fade,
            "supports_fan_expected_result": self.supports_fan_expected_result,
            "fan_light_color_temp_kelvin": dict(self.fan_light_color_temp_kelvin),
            "supports_switch_indicator_led": self.supports_switch_indicator_led,
            "timer_modes": list(self.timer_modes),
            "supports_hold_time": self.supports_hold_time,
            "supports_brightness_threshold": self.supports_brightness_threshold,
            "brightness_threshold_options": list(self.brightness_threshold_options),
            "supports_motion_sensitivity": self.supports_motion_sensitivity,
            "motion_sensitivity_options": list(self.motion_sensitivity_options),
            "supports_gate": self.supports_gate,
            "gate_doors": self.gate_doors,
            "post_add_mode_selection": dict(self.post_add_mode_selection),
            "capability_hints": dict(self.capability_hints),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeviceCapabilities":
        return cls(
            is_gateway=bool(data.get("is_gateway", False)),
            supports_local_inventory_53216=bool(data.get("supports_local_inventory_53216", True)),
            is_light=bool(data.get("is_light", False)),
            is_switch=bool(data.get("is_switch", False)),
            switch_type=str(data.get("switch_type", "")),
            supports_onoff=bool(data.get("supports_onoff", True)),
            supports_dimming=bool(data.get("supports_dimming", False)),
            supports_color=bool(data.get("supports_color", False)),
            color_runtime_encoding=str(data.get("color_runtime_encoding", "")),
            color_runtime_white_preferred_tail=int(data.get("color_runtime_white_preferred_tail", -1)),
            supports_color_temp=bool(data.get("supports_color_temp", False)),
            color_temp_runtime_encoding=str(data.get("color_temp_runtime_encoding", "")),
            combined_runtime_encoding=str(data.get("combined_runtime_encoding", "")),
            color_temp_min_kelvin=int(data.get("color_temp_min_kelvin", 0)),
            color_temp_max_kelvin=int(data.get("color_temp_max_kelvin", 0)),
            color_temp_cct_min=int(data.get("color_temp_cct_min", 0)),
            color_temp_cct_max=int(data.get("color_temp_cct_max", 255)),
            supports_effects=bool(data.get("supports_effects", False)),
            effect_command_encoding=str(data.get("effect_command_encoding", "")),
            effect_names=list(data.get("effect_names") or []),
            supports_multi_channel=bool(data.get("supports_multi_channel", False)),
            supports_power_metering=bool(data.get("supports_power_metering", False)),
            supports_usb_subentity=bool(data.get("supports_usb_subentity", False)),
            supports_cover=bool(data.get("supports_cover", False)),
            cover_type=str(data.get("cover_type", "")),
            supports_sensor=bool(data.get("supports_sensor", data.get("supports_mode", False))),
            supports_contact_sensor=bool(data.get("supports_contact_sensor", False)),
            contact_sensor_type=str(data.get("contact_sensor_type", "")),
            supports_motion_sensor=bool(data.get("supports_motion_sensor", False)),
            supports_photocell_sensor=bool(data.get("supports_photocell_sensor", False)),
            supports_timer=bool(data.get("supports_timer", False)),
            is_fan=bool(data.get("is_fan", False)),
            supports_ac=bool(data.get("supports_ac", False)),
            fan_speed_count=coerce_fan_speed_count(data.get("fan_speed_count")),
            supports_fan_light=bool(data.get("supports_fan_light", False)),
            supports_fan_timer=bool(data.get("supports_fan_timer", False)),
            supports_fan_sleep_config=bool(data.get("supports_fan_sleep_config", False)),
            supports_fan_fade=bool(data.get("supports_fan_fade", False)),
            supports_fan_expected_result=bool(data.get("supports_fan_expected_result", False)),
            fan_light_color_temp_kelvin={
                str(name): int(kelvin)
                for name, kelvin in dict(data.get("fan_light_color_temp_kelvin") or {}).items()
            },
            supports_switch_indicator_led=bool(data.get("supports_switch_indicator_led", False)),
            timer_modes=list(data.get("timer_modes") or []),
            supports_hold_time=bool(data.get("supports_hold_time", False)),
            supports_brightness_threshold=bool(data.get("supports_brightness_threshold", False)),
            brightness_threshold_options=list(data.get("brightness_threshold_options") or []),
            supports_motion_sensitivity=bool(data.get("supports_motion_sensitivity", False)),
            motion_sensitivity_options=list(data.get("motion_sensitivity_options") or []),
            supports_gate=bool(data.get("supports_gate", False)),
            gate_doors=int(data.get("gate_doors", 0)),
            post_add_mode_selection=dict(data.get("post_add_mode_selection") or {}),
            capability_hints=dict(data.get("capability_hints") or {}),
        )


@dataclass
class DeviceRecord:
    """Normalized device entry."""

    id: int
    type: int
    stype: int
    model_no: str
    name: str
    mac: str
    version: Optional[int] = None
    version_source: str = VERSION_SOURCE_DEVICE_LIST

    left_name: Optional[str] = None
    right_name: Optional[str] = None

    rooms: List[Any] = field(default_factory=list)
    import_mode: Optional[int] = None
    raw_device: Dict[str, Any] = field(default_factory=dict)

    capabilities: DeviceCapabilities = field(default_factory=DeviceCapabilities)
    runtime: RuntimeState = field(default_factory=RuntimeState)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "stype": self.stype,
            "model_no": self.model_no,
            "name": self.name,
            "mac": self.mac,
            "version": self.version,
            "version_source": self.version_source,
            "left_name": self.left_name,
            "right_name": self.right_name,
            "rooms": list(self.rooms),
            "import_mode": self.import_mode,
            "raw_device": dict(self.raw_device),
            "capabilities": self.capabilities.to_dict(),
            "runtime": self.runtime.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeviceRecord":
        model_no = str(data.get("model_no") or "")
        capabilities = DeviceCapabilities.from_dict(dict(data.get("capabilities") or {}))
        model_caps = get_model_capabilities(model_no)
        capabilities.supports_ac = model_caps["supports_ac"]
        if not capabilities.is_gateway:
            capabilities.is_gateway = bool(model_caps.get("is_gateway", False))
        if capabilities.is_gateway:
            capabilities.supports_local_inventory_53216 = bool(
                model_caps.get("supports_local_inventory_53216", capabilities.supports_local_inventory_53216)
            )
        if capabilities.is_switch and not capabilities.switch_type:
            capabilities.switch_type = str(model_caps.get("switch_type", "switch"))
        if model_caps.get("supports_power_metering", False):
            capabilities.supports_power_metering = True
        if model_caps.get("supports_switch_indicator_led", False):
            capabilities.supports_switch_indicator_led = True
        for capability_name in (
            "is_fan",
            "supports_fan_light",
            "supports_fan_timer",
            "supports_fan_sleep_config",
            "supports_fan_fade",
            "supports_fan_expected_result",
        ):
            if model_caps.get(capability_name, False):
                setattr(capabilities, capability_name, True)
        # Not part of the boolean loop above: an integer, and it must survive a
        # value of 0 or a missing key by falling back rather than becoming 0.
        capabilities.fan_speed_count = coerce_fan_speed_count(model_caps.get("fan_speed_count"))
        for capability_name in model_caps.get("force_disabled_capabilities", []):
            if hasattr(capabilities, capability_name):
                setattr(capabilities, capability_name, False)
        if not capabilities.supports_fan_light:
            capabilities.fan_light_color_temp_kelvin = {}
        elif not capabilities.fan_light_color_temp_kelvin:
            capabilities.fan_light_color_temp_kelvin = dict(model_caps.get("fan_light_color_temp_kelvin") or {})
        if capabilities.supports_contact_sensor and not capabilities.contact_sensor_type:
            capabilities.contact_sensor_type = str(model_caps.get("contact_sensor_type", "standard_contact"))
        if capabilities.supports_cover and not capabilities.cover_type:
            capabilities.cover_type = str(model_caps.get("cover_type", ""))
        if capabilities.supports_effects and not capabilities.effect_command_encoding:
            capabilities.effect_command_encoding = str(model_caps.get("effect_command_encoding", ""))
            if not capabilities.effect_names:
                capabilities.effect_names = list(model_caps.get("effect_names") or [])
        if capabilities.color_runtime_white_preferred_tail < 0:
            capabilities.color_runtime_white_preferred_tail = int(model_caps.get("color_runtime_white_preferred_tail", -1))
        return cls(
            id=int(data.get("id", 0)),
            type=int(data.get("type", 0)),
            stype=int(data.get("stype", 0)),
            model_no=model_no,
            name=str(data.get("name") or ""),
            mac=str(data.get("mac") or ""),
            version=_normalize_optional_int(data.get("version")),
            version_source=str(data.get("version_source") or VERSION_SOURCE_DEVICE_LIST),
            left_name=data.get("left_name"),
            right_name=data.get("right_name"),
            rooms=list(data.get("rooms") or []),
            import_mode=data.get("import_mode"),
            raw_device=dict(data.get("raw_device") or {}),
            capabilities=capabilities,
            runtime=RuntimeState.from_dict(dict(data.get("runtime") or {})),
        )


@dataclass
class PixieInventory:
    """Top-level inventory model built after login."""

    home_id: str
    home_name: Optional[str]
    user_id: str
    net_id: Optional[str]
    mesh_net: Optional[str]
    mesh_net2: Optional[str]
    generated_at: datetime
    conf_index: List[int] = field(default_factory=list)
    gateway: Optional[GatewayIdentity] = None
    devices_by_id: Dict[int, DeviceRecord] = field(default_factory=dict)
    state_store: DeviceStateStore = field(default_factory=DeviceStateStore)

    @property
    def supports_local_inventory_53216(self) -> bool:
        """Return whether this Home's gateway supports local 53216 inventory."""
        if self.gateway is None:
            return True
        return bool(self.gateway.supports_local_inventory_53216)

    @staticmethod
    def _model_no(device_obj: Dict[str, Any]) -> str:
        return f"{int(device_obj.get('type', 0)):02d}{int(device_obj.get('stype', 0)):02d}"

    @staticmethod
    def _infer_capabilities(device_obj: Dict[str, Any], online_obj: Dict[str, Any]) -> DeviceCapabilities:
        dtype = int(device_obj.get("type", 0))
        dstype = int(device_obj.get("stype", 0))
        model_no = f"{dtype:02d}{dstype:02d}"
        cap = DeviceCapabilities()
        model_caps = get_model_capabilities(model_no)

        cap.is_gateway = model_caps["is_gateway"]
        cap.supports_local_inventory_53216 = model_caps["supports_local_inventory_53216"]
        cap.is_light = model_caps["is_light"]
        cap.is_switch = model_caps["is_switch"]
        cap.switch_type = model_caps["switch_type"]
        cap.supports_onoff = model_caps["supports_onoff"]
        cap.supports_dimming = model_caps["supports_dimming"]
        cap.supports_color = model_caps["supports_color"]
        cap.color_runtime_encoding = model_caps["color_runtime_encoding"]
        cap.color_runtime_white_preferred_tail = int(model_caps["color_runtime_white_preferred_tail"])
        cap.supports_color_temp = model_caps["supports_color_temp"]
        cap.color_temp_runtime_encoding = model_caps["color_temp_runtime_encoding"]
        cap.combined_runtime_encoding = model_caps["combined_runtime_encoding"]
        cap.color_temp_min_kelvin = int(model_caps["color_temp_min_kelvin"])
        cap.color_temp_max_kelvin = int(model_caps["color_temp_max_kelvin"])
        cap.color_temp_cct_min = int(model_caps["color_temp_cct_min"])
        cap.color_temp_cct_max = int(model_caps["color_temp_cct_max"])
        cap.supports_effects = model_caps["supports_effects"]
        cap.effect_command_encoding = model_caps["effect_command_encoding"]
        cap.effect_names = model_caps["effect_names"]
        cap.supports_multi_channel = model_caps["supports_multi_channel"]
        cap.supports_power_metering = bool(model_caps["supports_power_metering"])
        cap.supports_usb_subentity = model_caps["supports_usb_subentity"]
        cap.supports_cover = model_caps["supports_cover"]
        cap.cover_type = model_caps["cover_type"]
        cap.supports_sensor = model_caps["supports_sensor"]
        cap.supports_contact_sensor = model_caps["supports_contact_sensor"]
        cap.contact_sensor_type = model_caps["contact_sensor_type"]
        cap.supports_motion_sensor = model_caps["supports_motion_sensor"]
        cap.supports_photocell_sensor = model_caps["supports_photocell_sensor"]
        cap.supports_timer = model_caps["supports_timer"]
        cap.is_fan = model_caps["is_fan"]
        cap.supports_ac = model_caps["supports_ac"]
        cap.fan_speed_count = int(model_caps["fan_speed_count"])
        cap.supports_fan_light = model_caps["supports_fan_light"]
        cap.supports_fan_timer = model_caps["supports_fan_timer"]
        cap.supports_fan_sleep_config = model_caps["supports_fan_sleep_config"]
        cap.supports_fan_fade = model_caps["supports_fan_fade"]
        cap.supports_fan_expected_result = model_caps["supports_fan_expected_result"]
        cap.fan_light_color_temp_kelvin = dict(model_caps["fan_light_color_temp_kelvin"])
        cap.supports_switch_indicator_led = model_caps["supports_switch_indicator_led"]
        cap.timer_modes = model_caps["timer_modes"]
        cap.supports_hold_time = model_caps["supports_hold_time"]
        cap.supports_brightness_threshold = model_caps["supports_brightness_threshold"]
        cap.brightness_threshold_options = model_caps["brightness_threshold_options"]
        cap.supports_motion_sensitivity = model_caps["supports_motion_sensitivity"]
        cap.motion_sensitivity_options = model_caps["motion_sensitivity_options"]
        cap.supports_gate = model_caps["supports_gate"]
        cap.gate_doors = int(model_caps["gate_doors"])

        cap.capability_hints = {
            "model_no": model_no,
        }
        return cap

    @classmethod
    def _extract_gateway_identity(cls, devices: List[Dict[str, Any]]) -> Optional[GatewayIdentity]:
        for device_obj in devices:
            model_no = cls._model_no(device_obj)
            model_caps = get_model_capabilities(model_no)
            if not model_caps["is_gateway"]:
                continue

            gateway_mac = str(device_obj.get("mac") or "")
            return GatewayIdentity(
                gateway_mac=gateway_mac,
                model_no=model_no,
                model_name=hardware_list.get(model_no),
                gateway_id=parse_gateway_id(device_obj.get("bridgeName")),
                supports_local_inventory_53216=bool(model_caps.get("supports_local_inventory_53216", True)),
            )

        return None

    @classmethod
    def from_home_object(cls, home_obj: Dict[str, Any], user_id: str, source: str = "cloud_seed") -> "PixieInventory":
        now_ms = int(datetime.now().timestamp() * 1000)

        inv = cls(
            home_id=str(home_obj.get("objectId", "")),
            home_name=str(home_obj.get("name")) if home_obj.get("name") is not None else None,
            user_id=user_id,
            net_id=str(home_obj.get("netID")) if home_obj.get("netID") is not None else None,
            mesh_net=str(home_obj.get("meshNet")) if home_obj.get("meshNet") is not None else None,
            mesh_net2=str(home_obj.get("meshNet2")) if home_obj.get("meshNet2") is not None else None,
            generated_at=datetime.now(),
            conf_index=[
                int(value)
                for value in (home_obj.get("ConfIndex") or home_obj.get("confIndex") or [])
                if isinstance(value, (int, float, str)) and str(value).strip().lstrip("-").isdigit()
            ],
        )

        online_map = home_obj.get("onlineList") or {}
        devices = home_obj.get("deviceList") or []
        inv.gateway = cls._extract_gateway_identity(devices)

        for d in devices:
            dev_id = int(d.get("id", 0))
            online = online_map.get(str(dev_id), {}) if isinstance(online_map, dict) else {}
            online_value = online.get("online") if isinstance(online, dict) else None
            is_online = online_value_is_online(online_value)

            rec = DeviceRecord(
                id=dev_id,
                type=int(d.get("type", 0)),
                stype=int(d.get("stype", 0)),
                model_no=cls._model_no(d),
                name=str(d.get("name") or d.get("bridgeName") or d.get("mac") or f"device_{dev_id}"),
                mac=str(d.get("mac", "")),
                version=_normalize_optional_int(d.get("version")),
                version_source=VERSION_SOURCE_DEVICE_LIST,
                left_name=d.get("left_name"),
                right_name=d.get("right_name"),
                rooms=list(d.get("rooms") or []),
                import_mode=d.get("importMode"),
                raw_device=dict(d),
            )

            rec.capabilities = cls._infer_capabilities(d, online)

            # Runtime state is seeded ONLY from onlineList.
            runtime_state = RuntimeState(
                online=online_value,
                presence="online" if is_online else "offline",
                br=_normalize_optional_int(online.get("br")),
                cct=_normalize_optional_int(online.get("cct")) if rec.capabilities.supports_color_temp else None,
                r=_normalize_optional_int(online.get("r")),
                mode=_normalize_optional_int(online.get("mode")),
                relay=_normalize_optional_int(online.get("relay")),
                raw=dict(online),
                last_source=source,
                last_updated_ms=now_ms,
            )
            if rec.capabilities.supports_contact_sensor:
                arm_value = online.get("arm")
                sensor_value = online.get("sensor")
                runtime_state.armed = bool(int(arm_value)) if _normalize_optional_int(arm_value) is not None else None
                normalized_sensor = _normalize_optional_int(sensor_value)
                if normalized_sensor is not None:
                    runtime_state.contact_active = normalized_sensor == 0
            if rec.capabilities.color_runtime_encoding:
                online_hue_state = decode_color_runtime_hue_for_capabilities(rec.capabilities, online.get("hue"))
                if isinstance(online_hue_state.get("rgb"), list):
                    runtime_state.rgb = [int(channel) for channel in online_hue_state["rgb"]]
                if "effect" in online_hue_state:
                    runtime_state.effect = online_hue_state.get("effect")
            # Seed timer duration from device state (already in seconds).
            if rec.capabilities.supports_timer:
                dev_state = d.get("state") if isinstance(d.get("state"), dict) else {}
                timer_seconds = _normalize_optional_int(dev_state.get("second"))
                if timer_seconds is not None and timer_seconds > 0:
                    runtime_state.timer_total_seconds = timer_seconds
                # Default to timer mode when light is off (matches device behaviour:
                # turning on without explicitly selecting override always starts timer).
                if runtime_state.mode is None:
                    runtime_state.mode = 1

            runtime_state.is_on = derive_is_on_from_state(
                rec.capabilities,
                runtime_state.br,
                runtime_state.r,
                runtime_state.mode,
                runtime_state.relay,
            )
            rec.runtime = inv.state_store.bind(rec.id, runtime_state)

            inv.devices_by_id[rec.id] = rec

        return inv

    @staticmethod
    def _default_ble_name(model_no: str, device_id: int, capabilities: DeviceCapabilities) -> str:
        """Return a Pixie-app-like default name for a BLE-only discovered device."""
        if capabilities.is_fan:
            label = "Fan"
        elif capabilities.supports_gate:
            label = "Gate"
        elif capabilities.supports_timer:
            label = "Timer"
        elif capabilities.supports_contact_sensor or capabilities.supports_motion_sensor or capabilities.supports_sensor:
            label = "Sensor"
        elif capabilities.supports_color:
            label = "RGB Strip"
        elif capabilities.supports_color_temp:
            label = "Light"
        elif capabilities.switch_type == "outlet":
            label = "Outlet"
        elif capabilities.is_switch:
            label = "Switch"
        elif capabilities.is_light:
            label = "Light"
        else:
            label = hardware_list.get(model_no, "Device")
        return f"{label} {int(device_id)}"

    @classmethod
    def from_ble_advertisements(
        cls,
        adverts: List[Any],
        *,
        home_name: str,
        membership: str,
    ) -> "PixieInventory":
        """Build a no-gateway Pixie inventory from matching long BLE advertisements."""
        now_ms = int(datetime.now().timestamp() * 1000)
        normalized_membership = str(membership or "").strip().lower()
        inv = cls(
            home_id=f"pixie_ble:{normalized_membership}",
            home_name=home_name,
            user_id="ble_only",
            net_id=None,
            mesh_net=normalized_membership,
            mesh_net2=normalized_membership,
            generated_at=datetime.now(),
            gateway=None,
        )

        for advert in adverts:
            if str(getattr(advert, "membership", "") or "").strip().lower() != normalized_membership:
                continue
            try:
                dev_id = int(getattr(advert, "device_id"))
                dtype = int(getattr(advert, "product_type"))
                dstype = int(getattr(advert, "product_stype"))
            except (TypeError, ValueError):
                continue
            if dev_id <= 0:
                continue
            model_no = f"{dtype:02d}{dstype:02d}"
            device_obj = {
                "id": dev_id,
                "type": dtype,
                "stype": dstype,
                "mac": str(getattr(advert, "mac", "") or ""),
            }
            cap = cls._infer_capabilities(device_obj, {})
            rec = DeviceRecord(
                id=dev_id,
                type=dtype,
                stype=dstype,
                model_no=model_no,
                name=cls._default_ble_name(model_no, dev_id, cap),
                mac=str(getattr(advert, "mac", "") or ""),
                version=_normalize_optional_int(getattr(advert, "version", None)),
                version_source=VERSION_SOURCE_BLE_ADVERTISEMENT,
            )
            rec.capabilities = cap
            runtime_state = RuntimeState(
                online=None,
                presence="offline",
                raw={
                    "ble_advertisement": {
                        "membership": normalized_membership,
                        "rssi": getattr(advert, "rssi", None),
                        "byte10": getattr(advert, "byte10", None),
                    }
                },
                last_source="ble_advertisement",
                last_updated_ms=now_ms,
            )
            runtime_state.is_on = derive_is_on_from_state(
                rec.capabilities,
                runtime_state.br,
                runtime_state.r,
                runtime_state.mode,
                runtime_state.relay,
            )
            rec.runtime = inv.state_store.bind(rec.id, runtime_state)
            inv.devices_by_id[rec.id] = rec

        return inv

    @staticmethod
    def _normalize_mac(mac: Any) -> str:
        raw = str(mac or "").replace(":", "").replace("-", "").strip().upper()
        if len(raw) != 12:
            return ""
        try:
            int(raw, 16)
        except ValueError:
            return ""
        return raw

    def preserve_ble_advertised_versions_from(self, previous: "PixieInventory | None") -> int:
        """Carry BLE-corrected firmware versions forward by MAC after inventory rebuild."""
        if previous is None:
            return 0
        previous_by_mac = {
            self._normalize_mac(record.mac): record
            for record in previous.devices_by_id.values()
            if self._normalize_mac(record.mac)
            and record.version_source == VERSION_SOURCE_BLE_ADVERTISEMENT
            and record.version is not None
        }
        preserved = 0
        for record in self.devices_by_id.values():
            previous_record = previous_by_mac.get(self._normalize_mac(record.mac))
            if previous_record is None:
                continue
            if record.version != previous_record.version or record.version_source != VERSION_SOURCE_BLE_ADVERTISEMENT:
                record.version = previous_record.version
                record.version_source = VERSION_SOURCE_BLE_ADVERTISEMENT
                preserved += 1
        return preserved

    def preserve_gate_settings_from(self, previous: "PixieInventory | None") -> int:
        """Carry learned gate settings forward by MAC after inventory rebuild."""
        if previous is None:
            return 0
        previous_by_mac = {
            self._normalize_mac(record.mac): record
            for record in previous.devices_by_id.values()
            if self._normalize_mac(record.mac) and record.capabilities.supports_gate
        }
        preserved = 0
        for record in self.devices_by_id.values():
            if not record.capabilities.supports_gate:
                continue
            previous_record = previous_by_mac.get(self._normalize_mac(record.mac))
            if previous_record is None:
                continue
            before = record.runtime.to_dict()
            record.runtime.gate_signal_width_seconds = previous_record.runtime.gate_signal_width_seconds
            record.runtime.door1_open_duration_ms = previous_record.runtime.door1_open_duration_ms
            record.runtime.door1_close_duration_ms = previous_record.runtime.door1_close_duration_ms
            record.runtime.door1_extra1_duration_ms = previous_record.runtime.door1_extra1_duration_ms
            record.runtime.door1_extra2_duration_ms = previous_record.runtime.door1_extra2_duration_ms
            record.runtime.door2_open_duration_ms = previous_record.runtime.door2_open_duration_ms
            record.runtime.door2_close_duration_ms = previous_record.runtime.door2_close_duration_ms
            record.runtime.door2_extra1_duration_ms = previous_record.runtime.door2_extra1_duration_ms
            record.runtime.door2_extra2_duration_ms = previous_record.runtime.door2_extra2_duration_ms
            after = record.runtime.to_dict()
            if any(before.get(key) != after.get(key) for key in (
                "gate_signal_width_seconds",
                "door1_open_duration_ms",
                "door1_close_duration_ms",
                "door1_extra1_duration_ms",
                "door1_extra2_duration_ms",
                "door2_open_duration_ms",
                "door2_close_duration_ms",
                "door2_extra1_duration_ms",
                "door2_extra2_duration_ms",
            )):
                preserved += 1
        return preserved

    def preserve_indicator_led_settings_from(self, previous: "PixieInventory | None") -> int:
        """Carry switch indicator LED settings forward by MAC after inventory rebuild."""
        if previous is None:
            return 0
        previous_by_mac = {
            self._normalize_mac(record.mac): record
            for record in previous.devices_by_id.values()
            if self._normalize_mac(record.mac) and record.capabilities.supports_switch_indicator_led
        }
        preserved = 0
        for record in self.devices_by_id.values():
            if not record.capabilities.supports_switch_indicator_led:
                continue
            previous_record = previous_by_mac.get(self._normalize_mac(record.mac))
            if previous_record is None:
                continue
            before = record.runtime.to_dict()
            record.runtime.indicator_led_on = previous_record.runtime.indicator_led_on
            record.runtime.indicator_led_off = previous_record.runtime.indicator_led_off
            after = record.runtime.to_dict()
            if (
                before.get("indicator_led_on") != after.get("indicator_led_on")
                or before.get("indicator_led_off") != after.get("indicator_led_off")
            ):
                preserved += 1
        return preserved

    def preserve_sensor_config_settings_from(self, previous: "PixieInventory | None") -> int:
        """Carry sensor configuration settings forward by MAC after inventory rebuild."""
        if previous is None:
            return 0
        previous_by_mac = {
            self._normalize_mac(record.mac): record
            for record in previous.devices_by_id.values()
            if self._normalize_mac(record.mac) and record.capabilities.supports_sensor
        }
        preserved = 0
        for record in self.devices_by_id.values():
            if not record.capabilities.supports_sensor:
                continue
            previous_record = previous_by_mac.get(self._normalize_mac(record.mac))
            if previous_record is None:
                continue
            before = record.runtime.to_dict()
            record.runtime.hold_time_seconds = previous_record.runtime.hold_time_seconds
            record.runtime.brightness_threshold = previous_record.runtime.brightness_threshold
            record.runtime.motion_sensitivity = previous_record.runtime.motion_sensitivity
            record.runtime.learned_brightness_threshold_raw = previous_record.runtime.learned_brightness_threshold_raw
            record.runtime.sensor_led_indicator = previous_record.runtime.sensor_led_indicator
            after = record.runtime.to_dict()
            if any(before.get(key) != after.get(key) for key in (
                "hold_time_seconds",
                "brightness_threshold",
                "motion_sensitivity",
                "learned_brightness_threshold_raw",
                "sensor_led_indicator",
            )):
                preserved += 1
        return preserved

    def preserve_plug_config_settings_from(self, previous: "PixieInventory | None") -> int:
        """Carry ESS105/BT plug config settings forward by MAC after inventory rebuild."""
        if previous is None:
            return 0
        previous_by_mac = {
            self._normalize_mac(record.mac): record
            for record in previous.devices_by_id.values()
            if self._normalize_mac(record.mac) and supports_plug_led_settings(record.capabilities)
        }
        preserved = 0
        for record in self.devices_by_id.values():
            if not supports_plug_led_settings(record.capabilities):
                continue
            previous_record = previous_by_mac.get(self._normalize_mac(record.mac))
            if previous_record is None:
                continue
            before = record.runtime.to_dict()
            record.runtime.plug_socket_led_indicator = previous_record.runtime.plug_socket_led_indicator
            record.runtime.plug_usb_led_indicator = previous_record.runtime.plug_usb_led_indicator
            record.runtime.outlet_all_device_control = previous_record.runtime.outlet_all_device_control
            after = record.runtime.to_dict()
            if any(before.get(key) != after.get(key) for key in (
                "plug_socket_led_indicator",
                "plug_usb_led_indicator",
                "outlet_all_device_control",
            )):
                preserved += 1
        return preserved

    def apply_ble_advertised_version(self, mac: str, version: int) -> DeviceRecord | None:
        """Apply a BLE-advertised firmware version by MAC, returning the changed record."""
        normalized_mac = self._normalize_mac(mac)
        if not normalized_mac:
            return None
        try:
            version_int = int(version)
        except (TypeError, ValueError):
            return None
        if version_int <= 0:
            return None
        for record in self.devices_by_id.values():
            if self._normalize_mac(record.mac) != normalized_mac:
                continue
            if record.version == version_int:
                return None
            record.version = version_int
            record.version_source = VERSION_SOURCE_BLE_ADVERTISEMENT
            return record
        return None

    def merge_ble_advertisement_inventory(self, scanned: "PixieInventory") -> Dict[str, int]:
        """Merge a BLE-only advertisement scan without deleting missing devices."""
        added = 0
        updated = 0
        existing_by_mac = {
            self._normalize_mac(record.mac): record
            for record in self.devices_by_id.values()
            if self._normalize_mac(record.mac)
        }

        for dev_id, scanned_record in scanned.devices_by_id.items():
            current = self.devices_by_id.get(dev_id)
            scanned_mac = self._normalize_mac(scanned_record.mac)
            if current is None and scanned_mac:
                current = existing_by_mac.get(scanned_mac)
                if current is not None and current.id != dev_id:
                    self.devices_by_id.pop(current.id, None)
                    self.state_store.states_by_id.pop(current.id, None)
                    current.id = dev_id
                    current.runtime = self.state_store.bind(dev_id, current.runtime)
                    self.devices_by_id[dev_id] = current
            if current is None:
                scanned_record.runtime = self.state_store.bind(scanned_record.id, scanned_record.runtime)
                self.devices_by_id[dev_id] = scanned_record
                if scanned_mac:
                    existing_by_mac[scanned_mac] = scanned_record
                added += 1
                continue

            changed = False
            for attr in ("type", "stype", "model_no", "mac", "version", "version_source"):
                new_value = getattr(scanned_record, attr)
                if getattr(current, attr) != new_value:
                    setattr(current, attr, new_value)
                    changed = True

            if current.capabilities.to_dict() != scanned_record.capabilities.to_dict():
                current.capabilities = scanned_record.capabilities
                changed = True

            current.runtime.raw["ble_advertisement"] = dict(
                scanned_record.runtime.raw.get("ble_advertisement") or {}
            )
            current.runtime.last_source = "ble_advertisement"
            current.runtime.last_updated_ms = scanned_record.runtime.last_updated_ms

            if changed:
                updated += 1
            if scanned_mac:
                existing_by_mac[scanned_mac] = current

        self.generated_at = datetime.now()
        return {
            "added": added,
            "updated": updated,
            "retained_missing": max(0, len(self.devices_by_id) - len(scanned.devices_by_id) - added),
        }

    def add_or_update_ble_identity_device(
        self,
        identity: Any,
        *,
        device_id: int,
        name: Optional[str] = None,
        model_no_override: Optional[str] = None,
        source: str = "ble_provisioning",
    ) -> DeviceRecord:
        """Add or update one device from a decoded Pixie BLE identity."""
        dev_id = int(device_id)
        if model_no_override:
            model_no = str(model_no_override)
            try:
                dtype = int(model_no[:2])
                dstype = int(model_no[2:])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid Pixie model override {model_no_override!r}") from exc
        else:
            dtype = int(getattr(identity, "product_type"))
            dstype = int(getattr(identity, "product_stype"))
            model_no = f"{dtype:02d}{dstype:02d}"
        identity_mac = self._normalize_mac(str(getattr(identity, "mac", "") or ""))
        if identity_mac:
            identity_mac = ":".join(identity_mac[i : i + 2] for i in range(0, 12, 2)).lower()
        else:
            identity_mac = str(getattr(identity, "mac", "") or "")
        device_obj = {
            "id": dev_id,
            "type": dtype,
            "stype": dstype,
            "mac": identity_mac,
        }
        cap = self._infer_capabilities(device_obj, {})
        normalized_mac = self._normalize_mac(device_obj["mac"])
        current = self.devices_by_id.get(dev_id)
        if current is None and normalized_mac:
            for candidate in self.devices_by_id.values():
                if self._normalize_mac(candidate.mac) == normalized_mac:
                    current = candidate
                    break
        if current is None:
            current = DeviceRecord(
                id=dev_id,
                type=dtype,
                stype=dstype,
                model_no=model_no,
                name=name or self._default_ble_name(model_no, dev_id, cap),
                mac=identity_mac,
                version=_normalize_optional_int(getattr(identity, "version", None)),
                version_source=VERSION_SOURCE_BLE_ADVERTISEMENT,
            )
            current.capabilities = cap
            current.runtime = self.state_store.bind(
                dev_id,
                RuntimeState(
                    online=None,
                    presence="offline",
                    raw={source: {"membership": getattr(identity, "membership", None)}},
                    last_source=source,
                    last_updated_ms=int(datetime.now().timestamp() * 1000),
                ),
            )
            self.devices_by_id[dev_id] = current
            return current

        if current.id != dev_id:
            self.devices_by_id.pop(current.id, None)
            self.state_store.states_by_id.pop(current.id, None)
            current.id = dev_id
            current.runtime = self.state_store.bind(dev_id, current.runtime)
            self.devices_by_id[dev_id] = current
        current.type = dtype
        current.stype = dstype
        current.model_no = model_no
        current.mac = identity_mac
        current.version = _normalize_optional_int(getattr(identity, "version", None))
        current.version_source = VERSION_SOURCE_BLE_ADVERTISEMENT
        current.capabilities = cap
        if name:
            current.name = name
        current.runtime.raw[source] = {"membership": getattr(identity, "membership", None)}
        current.runtime.last_source = source
        current.runtime.last_updated_ms = int(datetime.now().timestamp() * 1000)
        self.generated_at = datetime.now()
        return current

    def remove_device_by_ha_identifier(self, identifier: str) -> DeviceRecord | None:
        """Remove one physical device record by an HA device identifier."""
        normalized_identifier = str(identifier or "")
        for record in list(self.devices_by_id.values()):
            physical_identifier = f"device:{record.mac}" if record.mac else f"device:id:{record.id}"
            if (
                normalized_identifier == physical_identifier
                or normalized_identifier.startswith(f"{physical_identifier}:")
            ):
                self.devices_by_id.pop(record.id, None)
                self.state_store.states_by_id.pop(record.id, None)
                return record
        return None

    def apply_gwdata_bulk(self, records: List[Dict[str, Any]], source: str, *, full_snapshot: bool = False) -> int:
        """Apply GwData bulk records to runtime state for all known devices."""
        return self.state_store.apply_gwdata_bulk(
            self.devices_by_id,
            records,
            source,
            full_snapshot=full_snapshot,
        )

    def apply_device_update(self, device_id: int, *, source: str, **kwargs: Any) -> Optional[RuntimeState]:
        """Apply a normalized runtime patch to one inventory device."""
        return self.state_store.apply_device_update(
            self.devices_by_id,
            device_id,
            source=source,
            **kwargs,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "home_id": self.home_id,
            "home_name": self.home_name,
            "user_id": self.user_id,
            "net_id": self.net_id,
            "mesh_net": self.mesh_net,
            "mesh_net2": self.mesh_net2,
            "generated_at": self.generated_at.isoformat(),
            "conf_index": list(self.conf_index),
            "gateway": self.gateway.to_dict() if self.gateway is not None else None,
            "devices": [
                self.devices_by_id[dev_id].to_dict()
                for dev_id in sorted(self.devices_by_id)
            ],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PixieInventory":
        generated_at_raw = data.get("generated_at")
        try:
            generated_at = datetime.fromisoformat(str(generated_at_raw))
        except Exception:
            generated_at = datetime.now()

        inv = cls(
            home_id=str(data.get("home_id") or ""),
            home_name=str(data.get("home_name")) if data.get("home_name") is not None else None,
            user_id=str(data.get("user_id") or "unknown"),
            net_id=str(data.get("net_id")) if data.get("net_id") is not None else None,
            mesh_net=str(data.get("mesh_net")) if data.get("mesh_net") is not None else None,
            mesh_net2=str(data.get("mesh_net2")) if data.get("mesh_net2") is not None else None,
            generated_at=generated_at,
            conf_index=[
                int(value)
                for value in (data.get("conf_index") or [])
                if isinstance(value, (int, float, str)) and str(value).strip().lstrip("-").isdigit()
            ],
            gateway=GatewayIdentity.from_dict(dict(data.get("gateway") or {})) if isinstance(data.get("gateway"), dict) else None,
        )

        for rec_obj in data.get("devices") or []:
            if not isinstance(rec_obj, dict):
                continue
            rec = DeviceRecord.from_dict(rec_obj)
            rec.runtime = inv.state_store.bind(rec.id, rec.runtime)
            inv.devices_by_id[rec.id] = rec

        return inv

    def debug_lines(self) -> List[str]:
        lines: List[str] = []
        lines.append(
            f"Inventory: home={self.home_id} devices={len(self.devices_by_id)} netID={self.net_id} meshNet={self.mesh_net} meshNet2={self.mesh_net2}"
        )
        if self.gateway:
            lines.append(
                "Gateway: mac={mac} model={model_no} model_name={model_name} gateway_id={gateway_id}".format(
                    mac=self.gateway.gateway_mac,
                    model_no=self.gateway.model_no,
                    model_name=self.gateway.model_name,
                    gateway_id=self.gateway.gateway_id,
                )
            )

        for dev_id in sorted(self.devices_by_id.keys()):
            d = self.devices_by_id[dev_id]
            caps = []
            if d.capabilities.supports_onoff:
                caps.append("onoff")
            if d.capabilities.supports_dimming:
                caps.append("dimming")
            if d.capabilities.supports_color:
                caps.append("color")
            if d.capabilities.supports_color_temp:
                caps.append("color_temp")
            if d.capabilities.supports_effects:
                caps.append("effects")
            if d.capabilities.supports_multi_channel:
                caps.append("multi_channel")
            if d.capabilities.supports_usb_subentity:
                caps.append("usb_subentity")
            if d.capabilities.supports_cover:
                caps.append("cover")
            if d.capabilities.supports_sensor:
                caps.append("sensor")
            if d.capabilities.supports_motion_sensor:
                caps.append("motion_sensor")
            if d.capabilities.supports_photocell_sensor:
                caps.append("photocell_sensor")

            lines.append(
                " - id={id} model={model} name={name} caps=[{caps}] state_seed=(presence={presence}, is_on={is_on}, br={br}, cct={cct}, r={r}, mode={mode}, relay={relay}) src={src}".format(
                    id=d.id,
                    model=d.model_no,
                    name=d.name,
                    caps=", ".join(caps),
                    presence=d.runtime.presence,
                    is_on=d.runtime.is_on,
                    br=d.runtime.br,
                    cct=d.runtime.cct,
                    r=d.runtime.r,
                    mode=d.runtime.mode,
                    relay=d.runtime.relay,
                    src=d.runtime.last_source,
                )
            )

        return lines

    def debug_lines_verbose(self) -> List[str]:
        """Verbose inventory dump for protocol/debug analysis."""
        lines: List[str] = []
        lines.append(
            f"Inventory(verbose): home={self.home_id} devices={len(self.devices_by_id)} netID={self.net_id} meshNet={self.mesh_net} meshNet2={self.mesh_net2}"
        )
        if self.gateway:
            lines.append(
                " - gateway mac={mac} model={model_no} model_name={model_name} gateway_id={gateway_id}".format(
                    mac=self.gateway.gateway_mac,
                    model_no=self.gateway.model_no,
                    model_name=self.gateway.model_name,
                    gateway_id=self.gateway.gateway_id,
                )
            )

        for dev_id in sorted(self.devices_by_id.keys()):
            d = self.devices_by_id[dev_id]
            lines.append(f" - device id={d.id} name={d.name} model={d.model_no} mac={d.mac}")
            lines.append(
                "   identity: type={type} stype={stype} version={version} left_name={left} right_name={right}".format(
                    type=d.type,
                    stype=d.stype,
                    version=d.version,
                    left=d.left_name,
                    right=d.right_name,
                )
            )
            lines.append(
                "   network: importMode={im}".format(
                    im=d.import_mode,
                )
            )
            lines.append(
                "   flags: rooms={rooms}".format(
                    rooms=d.rooms,
                )
            )
            lines.append(
                "   capabilities: light={light} switch={switch} onoff={onoff} dimming={dim} color={color} color_temp={color_temp} effects={effects} multi_channel={multi} usb_subentity={usb} supports_cover={cover}".format(
                    light=d.capabilities.is_light,
                    switch=d.capabilities.is_switch,
                    onoff=d.capabilities.supports_onoff,
                    dim=d.capabilities.supports_dimming,
                    color=d.capabilities.supports_color,
                    color_temp=d.capabilities.supports_color_temp,
                    effects=d.capabilities.supports_effects,
                    multi=d.capabilities.supports_multi_channel,
                    usb=d.capabilities.supports_usb_subentity,
                    cover=d.capabilities.supports_cover,
                )
            )
            lines.append(
                f"   capability_hints: {json.dumps(d.capabilities.capability_hints, ensure_ascii=False, sort_keys=True)}"
            )
            lines.append(
                "   runtime: presence={presence} online={online} is_on={is_on} br={br} cct={cct} r={r} mode={mode} relay={relay} src={src} last_updated_ms={ts}".format(
                    presence=d.runtime.presence,
                    online=d.runtime.online,
                    is_on=d.runtime.is_on,
                    br=d.runtime.br,
                    cct=d.runtime.cct,
                    r=d.runtime.r,
                    mode=d.runtime.mode,
                    relay=d.runtime.relay,
                    src=d.runtime.last_source,
                    ts=d.runtime.last_updated_ms,
                )
            )
            lines.append(
                f"   runtime_raw: {json.dumps(d.runtime.raw, ensure_ascii=False, sort_keys=True)}"
            )

        return lines
