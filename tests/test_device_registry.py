"""Exercise Pixie registration and cleanup with a real HA device registry."""

import asyncio
from types import MappingProxyType, SimpleNamespace

from homeassistant import loader
from homeassistant.config_entries import ConfigEntries, ConfigEntry, SOURCE_IGNORE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers import frame

from custom_components.pixie_plus_local.climate import PixiePlusClimateEntity, _iter_climate_endpoints
from custom_components.pixie_plus_local.pixie_const import DOMAIN
from custom_components.pixie_plus_local.pixie_ha import (
    async_cleanup_orphaned_registry_entries,
    async_register_device_topology,
    parent_device_identifier,
    physical_device_identifier,
)
from custom_components.pixie_plus_local.pixie_inventory import PixieInventory
from custom_components.pixie_plus_local.pixie_value_profiles import get_model_capabilities, hardware_list


def test_registry_maintains_gateway_topology_without_deprecations(tmp_path, caplog):
    async def check():
        hass = HomeAssistant(str(tmp_path))
        frame.async_setup(hass)
        hass.data[loader.DATA_INTEGRATIONS] = {}
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        dr.async_setup(hass)
        await dr.async_load(hass)
        await er.async_load(hass)

        async def add_test_entry(title):
            entry = ConfigEntry(
                data={}, discovery_keys=MappingProxyType({}), domain=DOMAIN, version=1,
                minor_version=1, options={}, source=SOURCE_IGNORE, subentries_data=None,
                title=title, unique_id=title,
            )
            await hass.config_entries.async_add(entry)
            return entry

        entry = await add_test_entry('Pixie home')
        other = await add_test_entry('Other home')
        model = next(code for code in hardware_list if get_model_capabilities(code)['supports_ac'])
        inventory = PixieInventory.from_home_object({'objectId': 'test_home', 'deviceList': [{
            'id': 41, 'name': 'AC office', 'type': int(model[:2]), 'stype': int(model[2:]),
        }]}, 'test')
        registry = dr.async_get(hass)
        parent = (DOMAIN, parent_device_identifier(inventory))
        modern = hasattr(registry, 'async_get_device_by_identifier')
        if modern:
            # Identifiers need only be unique within a config entry on modern Core.
            registry.async_get_or_create(config_entry_id=other.entry_id, identifiers={parent})
        unrelated = registry.async_get_or_create(config_entry_id=other.entry_id, identifiers={(DOMAIN, 'other-device')})
        stale = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, 'stale-device')})
        await async_register_device_topology(hass, entry, inventory, domain=DOMAIN)
        assert not [r.getMessage() for r in caplog.records if r.name == 'homeassistant.helpers.frame'
                    and 'pixie_plus_local' in r.getMessage()]
        gateway, = [d for d in dr.async_entries_for_config_entry(registry, entry.entry_id) if parent in d.identifiers]
        controller, = [d for d in dr.async_entries_for_config_entry(registry, entry.entry_id)
                       if (DOMAIN, physical_device_identifier(inventory.devices_by_id[41])) in d.identifiers]
        assert controller.via_device_id == gateway.id
        runtime = SimpleNamespace(entry=entry, coordinator=SimpleNamespace(hass=hass, data=inventory),
                                  pixie_runtime=SimpleNamespace(inventory=inventory))
        endpoint, = _iter_climate_endpoints(inventory)
        info = PixiePlusClimateEntity(runtime, endpoint).device_info
        assert 'PC214AC/DK/BTAM' in info['model']
        if modern:
            assert info['via_device_id'] == gateway.id and 'via_device' not in info
        else:
            assert info['via_device'] == parent
        assert registry.async_get_or_create(config_entry_id=entry.entry_id, **info).id == controller.id
        await async_cleanup_orphaned_registry_entries(hass, entry, inventory, reason='test')
        assert registry.async_get(stale.id) is None
        assert registry.async_get(controller.id) is not None
        assert registry.async_get(unrelated.id) is not None
        deprecations = [r.getMessage() for r in caplog.records if r.name == 'homeassistant.helpers.frame'
                        and 'pixie_plus_local' in r.getMessage()]
        assert not deprecations, deprecations
        await hass.async_block_till_done()

    asyncio.run(check())
