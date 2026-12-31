"""Climate platform for Pixie Plus Local."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from time import monotonic
from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .pixie_ac import (
    AC_FAN_MODES,
    AC_MAX_TEMPERATURE,
    AC_MIN_TEMPERATURE,
    AC_MODES,
    AC_ROOM_MAX_AGE_SECONDS,
    AcStatus,
)
from .pixie_const import DOMAIN
from .pixie_ha import (
    PixieEndpoint,
    PixiePlusConfigEntryRuntimeData,
    PixiePlusCoordinatorEntity,
    device_added_signal,
    endpoint_unique_identifier,
    parent_device_identifier,
    physical_device_identifier,
)
from .pixie_inventory import PixieInventory

_AC_CONFIRM_TIMEOUT = 10.0
_SETPOINT_MODES = (HVACMode.COOL, HVACMode.HEAT)


def _iter_climate_endpoints(inventory: PixieInventory, device_id: int | None = None) -> list[PixieEndpoint]:
    gateway = parent_device_identifier(inventory)
    return [
        PixieEndpoint(
            device_id=record.id,
            endpoint_key="climate",
            command_target="climate",
            entity_unique_id=endpoint_unique_identifier(record, "climate"),
            device_identifier=physical_device_identifier(record),
            device_name=record.name,
            via_device_identifier=gateway,
            entity_name=None,
        )
        for record in sorted(inventory.devices_by_id.values(), key=lambda rec: rec.id)
        if record.capabilities.supports_ac and (device_id is None or record.id == device_id)
    ]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    runtime: PixiePlusConfigEntryRuntimeData = entry.runtime_data

    @callback
    def add_climates(device_id: int | None = None) -> None:
        if (inventory := runtime.pixie_runtime.inventory) is None:
            return
        endpoints = _iter_climate_endpoints(inventory, device_id)
        if endpoints:
            async_add_entities(PixiePlusClimateEntity(runtime, endpoint) for endpoint in endpoints)
            runtime.start_ac_room_polling()

    add_climates()
    entry.async_on_unload(async_dispatcher_connect(hass, device_added_signal(entry), add_climates))


class PixiePlusClimateEntity(PixiePlusCoordinatorEntity, ClimateEntity):
    """A Pixie AC controller, with appliance reports as the source of truth."""

    _attr_hvac_modes = [HVACMode.OFF, *(HVACMode(mode) for mode in AC_MODES.values())]
    _attr_fan_modes = list(AC_FAN_MODES.values())
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
    )
    _attr_min_temp = AC_MIN_TEMPERATURE
    _attr_max_temp = AC_MAX_TEMPERATURE
    _attr_target_temperature_step = 1
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # Core versions predating the native climate properties still use this name.
    _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, runtime: PixiePlusConfigEntryRuntimeData, endpoint: PixieEndpoint) -> None:
        super().__init__(runtime, endpoint, domain=DOMAIN)
        self._command_lock = asyncio.Lock()

    @property
    def _ac_status(self) -> AcStatus | None:
        return self.record.runtime.ac_status

    @property
    def hvac_mode(self) -> HVACMode | None:
        if (status := self._ac_status) is None:
            return None
        if not status.is_on:
            return HVACMode.OFF
        return HVACMode(status.mode) if status.mode is not None else None

    @property
    def fan_mode(self) -> str | None:
        return status.fan if (status := self._ac_status) else None

    @property
    def native_target_temperature(self) -> int | None:
        if (status := self._ac_status) and status.is_on and status.mode in _SETPOINT_MODES:
            return status.target_temperature
        return None

    target_temperature = native_target_temperature

    @property
    def native_current_temperature(self) -> int | None:
        reading = self.record.runtime.ac_room_reading
        if reading is not None and monotonic() - reading.received_at < AC_ROOM_MAX_AGE_SECONDS:
            return reading.temperature
        return None

    current_temperature = native_current_temperature

    async def _async_send_ac(self, action: str, value: Any) -> None:
        try:
            await self.runtime_data.async_send_local_command(
                self.hass, command_device_id=self.endpoint.device_id,
                command_ac_action=action, command_ac_value=value,
            )
        except Exception as exc:
            raise HomeAssistantError(f"Could not send Pixie AC {action} command") from exc

    async def _async_wait_for_state(self, condition: Callable[[AcStatus], bool], error: str) -> None:
        reported = asyncio.Event()

        @callback
        def check() -> None:
            live = self.coordinator.data.devices_by_id.get(self.endpoint.device_id)
            if live and live.runtime.presence == "online" and (state := live.runtime.ac_status) and condition(state):
                reported.set()
            else:
                reported.clear()

        remove_listener = self.coordinator.async_add_listener(check)
        try:
            check()
            async with asyncio.timeout(_AC_CONFIRM_TIMEOUT):
                while True:
                    await reported.wait()
                    check()
                    if reported.is_set():
                        break
        except TimeoutError as exc:
            raise HomeAssistantError(error) from exc
        finally:
            remove_listener()

    async def _async_select_mode(self, mode: HVACMode) -> None:
        if mode == HVACMode.OFF:
            await self._async_send_ac("power", False)
            return
        if not ((status := self._ac_status) and status.is_on):
            await self._async_send_ac("power", True)
            await self._async_wait_for_state(lambda state: state.is_on, "Pixie AC did not confirm power on")
        if self.hvac_mode != mode:
            await self._async_send_ac("mode", mode.value)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode not in self.hvac_modes:
            raise ServiceValidationError(f"Unsupported Pixie AC mode: {hvac_mode}")
        async with self._command_lock:
            await self._async_select_mode(HVACMode(hvac_mode))

    async def async_turn_on(self) -> None:
        """Restore the appliance's last mode instead of selecting HA's default."""
        async with self._command_lock:
            await self._async_send_ac("power", True)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        if fan_mode not in self.fan_modes:
            raise ServiceValidationError(f"Unsupported Pixie AC fan speed: {fan_mode}")
        async with self._command_lock:
            await self._async_send_ac("fan", fan_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if (
            isinstance(temperature, bool) or not isinstance(temperature, (int, float))
            or not AC_MIN_TEMPERATURE <= temperature <= AC_MAX_TEMPERATURE
            or temperature != int(temperature)
        ):
            raise ServiceValidationError("Pixie AC setpoints require a whole number from 17 to 31 °C")
        requested_mode = kwargs.get("hvac_mode")
        async with self._command_lock:
            if requested_mode is not None:
                if requested_mode not in _SETPOINT_MODES:
                    raise ServiceValidationError("Pixie AC setpoints are available in Cool or Heat")
                mode = HVACMode(requested_mode)
                await self._async_select_mode(mode)
                await self._async_wait_for_state(
                    lambda state: state.is_on and state.mode == mode,
                    "Pixie AC did not confirm the requested mode; the setpoint was not sent",
                )
            if self.hvac_mode not in _SETPOINT_MODES:
                raise ServiceValidationError("Turn on Cool or Heat before setting the Pixie AC temperature")
            await self._async_send_ac("temperature", int(temperature))
