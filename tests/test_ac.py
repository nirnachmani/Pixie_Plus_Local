"""Offline AC regressions with redacted/transplanted application packets."""
import asyncio
from types import SimpleNamespace

import pytest

from custom_components.pixie_plus_local.pixie_inventory import PixieInventory
from custom_components.pixie_plus_local.pixie_runtime import PixieAuthHandler
from custom_components.pixie_plus_local.pixie_value_profiles import MODEL_CAPABILITIES, hardware_list

AC_ID = 41


def ac_model():
    return next(code for code, name in hardware_list.items() if name.endswith('PC214AC/DK/BTAM'))


def test_model_profile_and_old_cache_recognize_ac():
    model = ac_model()
    assert MODEL_CAPABILITIES[model]['supports_ac']
    inventory = PixieInventory.from_home_object({'deviceList': [{
        'id': AC_ID, 'name': 'AC office', 'type': int(model[:2]), 'stype': int(model[2:]),
    }]}, 'test')
    rec = inventory.devices_by_id[AC_ID]
    assert rec.capabilities.supports_ac
    assert not (rec.capabilities.is_fan or rec.capabilities.is_light or rec.capabilities.is_switch)
    saved = rec.to_dict()
    del saved['capabilities']['supports_ac']
    assert type(rec).from_dict(saved).capabilities.supports_ac


@pytest.fixture
def handler():
    model = ac_model()
    h = PixieAuthHandler()
    h.inventory = PixieInventory.from_home_object({'deviceList': [
        {'id': AC_ID, 'name': 'AC office', 'type': int(model[:2]), 'stype': int(model[2:])},
        {'id': 42, 'name': 'fan', 'type': 6, 'stype': 15},
    ]}, 'test')
    return h


@pytest.mark.parametrize('bulk', [False, True])
def test_status_routes_share_ac_values(handler, bulk):
    tail = '2a a3 50 20' if bulk else ''
    # Device is off with Heat, High, 26°C retained. Never derive power from fan.
    assert handler.apply_bledata_hex('641b1000000000dc1102 29 a3 04 39 ' + tail) == 1 + bulk
    r = handler.inventory.devices_by_id[AC_ID].runtime
    assert not r.is_on
    assert (r.ac_status.mode, r.ac_status.fan, r.ac_status.target_temperature) == ('heat', 'high', 26)
    assert r.presence == 'online'


def test_room_reply_routes_by_capability_without_touching_ac_status(handler):
    handler.apply_bledata_hex('641b1000000000dc1102 29 a3 93 28')
    assert handler.apply_bledata_hex('01020329000000d36969b9000015000000000000') == 1
    r = handler.inventory.devices_by_id[AC_ID].runtime
    assert r.ac_room_reading.temperature == 21
    assert r.is_on and r.ac_status.target_temperature == 19
    assert handler.decode_bledata_hex('0102032a000000d36969b9000015000000000000')['kind'] == 'fan_timer_status'
    assert not handler.apply_bledata_hex('01020329000000d36969b90000150000000000')
    assert r.ac_room_reading.temperature == 21
    assert handler.apply_bledata_hex('01020329000000d36969b9000063000000000000') == 1
    assert r.ac_room_reading.temperature is None


@pytest.mark.parametrize(('action', 'value', 'opcode', 'tail', 'repeat'), [
    ('power', True, 'c16969', '01000100000033010000', 0),
    ('power', False, 'c16969', '01000000000033010000', 0),
    ('mode', 'heat', 'c16969', '02000200000033010000', 0),
    ('fan', 'auto', 'c16969', '04000000000033010000', 0),
    ('temperature', 31, 'c16969', '03001f00000033010000', 0),
    ('read_room', None, 'f96b69', '00000000000000000000', 1),
])
def test_shared_ac_command_plan(handler, action, value, opcode, tail, repeat):
    plan = handler.build_core_command_plan(dict(command_device_id=AC_ID, command_ac_action=action, command_ac_value=value))
    assert plan.optimistic_intent is None
    packet, = plan.packets
    assert packet.tcp_repeat == repeat
    assert packet.command_hex[6:] == '03042900' + opcode + tail


@pytest.mark.parametrize(('device', 'action', 'value'), [
    (AC_ID, 'temperature', 16), (AC_ID, 'temperature', 32), (AC_ID, 'temperature', 19.5),
    (AC_ID, 'mode', 'auto'), (AC_ID, 'power', 1), (42, 'power', True),
])
def test_ac_commands_reject_unsupported_inputs(handler, device, action, value):
    from custom_components.pixie_plus_local.pixie_runtime import PixieAuthError

    with pytest.raises(PixieAuthError):
        handler.build_core_command_plan(dict(command_device_id=device, command_ac_action=action, command_ac_value=value))


def test_climate_registration_and_power_then_mode(handler):
    from homeassistant.components.climate import HVACMode
    from custom_components.pixie_plus_local.climate import PixiePlusClimateEntity, _iter_climate_endpoints
    from custom_components.pixie_plus_local.pixie_const import PLATFORMS

    assert 'climate' in PLATFORMS
    endpoint, = _iter_climate_endpoints(handler.inventory)
    assert endpoint.device_id == AC_ID
    traffic = []
    listeners = []
    loop = None

    def add_listener(listener):
        listeners.append(listener)
        return lambda: listeners.remove(listener)

    def report(yz):
        handler.apply_bledata_hex(f'641b1000000000dc110229a3{yz}')
        for listener in list(listeners):
            listener()

    async def send(_hass, **kw):
        handler.build_core_command_plan(kw)
        action, value = kw['command_ac_action'], kw['command_ac_value']
        traffic.append((action, value))
        if action == 'power' and value:
            loop.call_soon(report, '9328')
        elif action == 'mode':
            # The other controller is the master: appliance confirms Cool, not requested Heat.
            loop.call_soon(report, '9328')

    coordinator = SimpleNamespace(data=handler.inventory, async_add_listener=add_listener)
    manager = SimpleNamespace(coordinator=coordinator, pixie_runtime=handler, async_send_local_command=send)
    entity = PixiePlusClimateEntity(manager, endpoint)
    entity.hass = object()

    async def scenario():
        nonlocal loop
        loop = asyncio.get_running_loop()
        report('9228')
        assert entity.hvac_mode == HVACMode.OFF
        await entity.async_set_hvac_mode(HVACMode.HEAT)
        await asyncio.sleep(0)
        assert traffic == [('power', True), ('mode', 'heat')]
        assert not listeners
        assert entity.hvac_mode == HVACMode.COOL
        traffic.clear()
        report('9228')
        await entity.async_set_hvac_mode(HVACMode.COOL)
        assert traffic == [('power', True)]
        assert entity.hvac_mode == HVACMode.COOL
        assert (entity.min_temp, entity.max_temp, entity.target_temperature_step) == (17, 31, 1)
        assert 'PC214AC/DK/BTAM' in entity.device_info['model']

    asyncio.run(scenario())


def test_room_poll_staggers_units_and_repeats_at_60_seconds(handler, monkeypatch):
    from custom_components.pixie_plus_local import pixie_ha

    async def scenario():
        inventory = handler.inventory
        second_ac = type(inventory.devices_by_id[AC_ID]).from_dict(inventory.devices_by_id[AC_ID].to_dict())
        second_ac.id = 43
        inventory.devices_by_id[43] = second_ac
        inventory.state_store.bind(43, second_ac.runtime)
        for n in (AC_ID, 43):
            inventory.devices_by_id[n].runtime.presence = 'online'
        sent = []
        now = 1000.0
        monkeypatch.setattr(pixie_ha, 'monotonic', lambda: now)
        fake_hass = SimpleNamespace(async_create_task=asyncio.create_task)
        mgr = pixie_ha.PixiePlusConfigEntryRuntimeData(
            handler=handler, cloud_params=SimpleNamespace(home_name='test'), pixie_runtime=handler,
            coordinator=SimpleNamespace(hass=fake_hass), entry=SimpleNamespace(pref_disable_polling=False),
        )
        mgr.is_any_runtime_healthy = lambda: True

        async def send(hass, **kw):
            assert hass is fake_hass
            assert kw['command_ac_action'] == 'read_room'
            sent.append((now, kw['command_device_id']))

        mgr.async_send_local_command = send
        mgr._handle_ac_room_poll_tick()
        mgr._handle_ac_room_poll_tick()
        await asyncio.sleep(0)
        assert sent == [(1000, AC_ID)]
        now = 1001
        mgr._handle_ac_room_poll_tick()
        await asyncio.sleep(0)
        assert sent[-1] == (1001, 43)
        now = 1059
        mgr._handle_ac_room_poll_tick()
        await asyncio.sleep(0)
        assert len(sent) == 2
        now = 1060
        mgr._handle_ac_room_poll_tick()
        await asyncio.sleep(0)
        assert sent[-1] == (1060, AC_ID)
        mgr.is_any_runtime_healthy = lambda: False
        mgr._handle_ac_room_poll_tick()
        mgr.is_any_runtime_healthy = lambda: True
        now = 1062
        mgr._handle_ac_room_poll_tick()
        await asyncio.sleep(0)
        assert sent[-1] == (1062, AC_ID)

    asyncio.run(scenario())


def test_bluetooth_reuses_ac_command_and_reply_paths(handler):
    from custom_components.pixie_plus_local.pixie_ble import PixieBluetoothRuntime, _decode_ble_payload

    bt = object.__new__(PixieBluetoothRuntime)
    bt.command_builder = handler
    bt.inventory = handler.inventory
    bt._access_node_reply_route_node_id = lambda: None
    kwargs = dict(command_device_id=AC_ID, command_ac_action='read_room')
    reference = bytes.fromhex(handler.build_core_command_plan(kwargs).packets[0].command_hex)
    (packet, _), = bt._build_plain_1912_packets(kwargs)
    assert packet[3:] == reference[3:]
    body = bytes.fromhex('d36969b9000015000000000000')
    assert bt._apply_ble_payload_hint(_decode_ble_payload(bytes.fromhex('01020329000000'), body)) == 1
    assert handler.inventory.devices_by_id[AC_ID].runtime.ac_room_reading.temperature == 21


def test_stale_room_temperature_does_not_change_climate_state(handler, monkeypatch):
    from custom_components.pixie_plus_local import climate

    handler.apply_bledata_hex('641b1000000000dc110229a39228')
    handler.apply_bledata_hex('01020329000000d36969b9000015000000000000')
    data = handler.inventory.devices_by_id[AC_ID].runtime
    manager = SimpleNamespace(
        coordinator=SimpleNamespace(data=handler.inventory), pixie_runtime=handler,
        is_any_runtime_healthy=lambda: True,
    )
    endpoint, = climate._iter_climate_endpoints(handler.inventory)
    entity = climate.PixiePlusClimateEntity(manager, endpoint)
    monkeypatch.setattr(climate, 'monotonic', lambda: data.ac_room_reading.received_at + 899)
    assert entity.current_temperature == 21
    monkeypatch.setattr(climate, 'monotonic', lambda: data.ac_room_reading.received_at + 900)
    assert entity.current_temperature is None and entity.available and entity.hvac_mode == 'off'
