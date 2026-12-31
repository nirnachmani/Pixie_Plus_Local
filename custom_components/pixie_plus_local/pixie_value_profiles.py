#!/usr/bin/env python3
"""Model-level value-byte decoding profiles.

Keep this file simple and editable (similar to const.py style) so new models can
be added without touching parser logic.
"""

from __future__ import annotations

import colorsys
from typing import Any, Dict, Optional


# Fallback speed count for a fan model whose profile does not state one. 9 is
# what every fan used before per-model counts existed, so an unprofiled fan
# keeps its previous behaviour byte for byte.
DEFAULT_FAN_SPEED_COUNT = 9

EFFECT_COMMAND_CODES: Dict[str, str] = {
    "flash": "01",
    "strobe": "02",
    "smooth": "03",
    "fade": "04",
}

EFFECT_COMMAND_TEMPLATES: Dict[str, str] = {
    "flash": "1c9df8f200",
    "strobe": "9db400f000",
    "smooth": "1e9df8f200",
    "fade": "9fb400f000",
}

EFFECT_COMMAND_ENCODINGS = {
    "legacy": EFFECT_COMMAND_CODES,
    "template": EFFECT_COMMAND_TEMPLATES,
}

GATE_POST_ADD_MODE_SELECTION = {
    "key": "gate_mode",
    "title": "Gate mode",
    "default": "roller_1",
    "firmware_ranges": [
        {
            "min": 15,
            "choices": [
                {
                    "value": "roller_1",
                    "label": "Roller door, 1 door",
                    "result_model_no": "1201",
                    "command_device_id": 0,
                    "command_body_hex": "f86b6901010c",
                    "ack_prefix_hex": "d36969b8010c",
                },
                {
                    "value": "roller_2",
                    "label": "Roller door, 2 doors",
                    "result_model_no": "1217",
                    "command_device_id": 0,
                    "command_body_hex": "f86b6901110c",
                    "ack_prefix_hex": "d36969b8110c",
                },
                {
                    "value": "swing",
                    "label": "Swing gate",
                    "result_model_no": "1202",
                    "command_device_id": 0,
                    "command_body_hex": "f86b6901020c",
                    "ack_prefix_hex": "d36969b8020c",
                },
                {
                    "value": "sliding",
                    "label": "Sliding gate",
                    "result_model_no": "1203",
                    "command_device_id": 0,
                    "command_body_hex": "f86b6901030c",
                    "ack_prefix_hex": "d36969b8030c",
                },
            ],
        },
    ],
}

CONTACT_POST_ADD_MODE_SELECTION = {
    "key": "contact_mode",
    "title": "Contact sensor mode",
    "default": "door",
    "firmware_ranges": [
        {
            "min": 1,
            "choices": [
                {
                    "value": "door",
                    "label": "Door",
                    "result_model_no": "3010",
                    "command_device_id": 0,
                    "command_body_hex": "f86b69010a1e0000",
                    "ack_prefix_hex": "d36969b80a1e",
                },
                {
                    "value": "latch",
                    "label": "Latch",
                    "result_model_no": "3011",
                    "command_device_id": 0,
                    "command_body_hex": "f86b69010b1e0000",
                    "ack_prefix_hex": "d36969b80b1e",
                },
                {
                    "value": "pulse",
                    "label": "Pulse",
                    "result_model_no": "3012",
                    "command_device_id": 0,
                    "command_body_hex": "f86b69010c1e0000",
                    "ack_prefix_hex": "d36969b80c1e",
                },
            ],
        },
    ],
}

STARTUP_CONFIG_REFRESH_SPECS = (
    {
        "key": "timer_settings",
        "match_capabilities": ("supports_timer",),
        "command_kwargs": {
            "command_timer_action": "poll",
        },
    },
    {
        "key": "fan_sleep_settings",
        "match_capabilities": ("supports_fan_sleep_config",),
        "command_kwargs": {
            "command_fan_action": "refresh_sleep_settings",
        },
    },
    {
        "key": "sensor_settings",
        "match_any_capabilities": (
            "supports_hold_time",
            "supports_brightness_threshold",
            "supports_motion_sensitivity",
        ),
        "command_kwargs": {
            "command_timer_action": "poll",
        },
    },
    {
        "key": "sensor_advanced_settings",
        "match_capabilities": ("supports_sensor",),
        "command_kwargs": {
            "command_sensor_param": "advanced_settings",
            "command_sensor_param_value": 0,
        },
    },
    {
        "key": "gate_settings",
        "match_capabilities": ("supports_gate",),
        "command_kwargs": {
            "command_gate_param": "refresh_settings",
        },
    },
    {
        "key": "indicator_led_settings",
        "match_capabilities": ("supports_switch_indicator_led",),
        "command_kwargs": {
            "command_indicator_led_action": "poll",
        },
    },
    {
        "key": "plug_led_settings",
        "match_capabilities": ("supports_usb_subentity",),
        "command_kwargs": {
            "command_indicator_led_action": "poll",
        },
    },
)

INDICATOR_LED_OPTIONS = {
    0: "off",
    1: "bright blue",
    2: "dim blue",
    3: "bright orange",
    4: "dim orange",
}
INDICATOR_LED_ON_VALUES = (1, 3, 4, 0)
INDICATOR_LED_OFF_VALUES = (2, 3, 4, 0)


# Human-readable model names (optional but useful for logs/debug).
hardware_list = {
    "0151": "Smart Aircon Controller for Daikin - PC214AC/DK/BTAM",
    "0102": "Gateway G3 - SGW3BTAM",
    "0111": "Gateway - SGW/BT",
    "2213": "Smart Switch G3 - SWL600BTAM",
    "2211": "Smart Switch - Unknown Model",
    "2313": "Smart dimmer G3 - SDD300BTAM",
    "2013": "rippleSHIELD DIMMER - SDD400SFI",
    "0107": "Smart plug - ESS105/BT",
    "2702": "Flexi smart LED strip - FLP12V2M/RGBBT",
    "2402": "Flexi Streamline - FLP24V2M",
    "2449": "DALI Lighting Controller - PC155DLB/R/BTAM",
    "2403": "LED Strip Controller - LT8915DIM/BT",
    "0208": "Smart Socket Outlet - SP023/BTAM",
    "1002": "Dual Relay Control - PC206DR/R/BTAM",
    "1102": "Blind & Signal Control - PC206BS/R/BTAM",
    "1202": "Gate & Door Control - PC206GD/R/BTAM (Swing Gate)",
    "1203": "Gate & Door Control - PC206GD/R/BTAM (Sliding Gate)",
    "1217": "Gate & Door Control - PC206GD/R/BTAM (Roller Door, 2 doors)",
    "1201": "Gate & Door Control - PC206GD/R/BTAM (Roller Door, 1 door)",
    "2212": "Smart Switch G2 - SWL350BT",
    "2312": "Smart Dimmer G2 - SDD350BT",
    "2311": "Smart Dimmer G2 - SDD350BT",
    "3011": "Contact Sensor Transceiver - PC100CS/R/BTAM (Latch mode)",
    "3010": "Contact Sensor Transceiver - PC100CS/R/BTAM (Door sensor mode)",
    "3012": "Contact Sensor Transceiver - PC100CS/R/BTAM (Pulse mode)",
    "3001": "Smart passive infrared motion sensor - SMS861CD/BTAM",
    "3002": "Smart passive infrared motion sensor - SMS862WF/WH/BTAM",    
    "2113": "Smart Timer Switch - STS600BTAM",
    "0615": "Hunter Pacific ceiling fan",
    "0915": "Hunter Pacific ceiling fan",
    "5715": "Hunter Pacific ceiling fan",
    "2552": "Smart Dimmer rippleSHIELD - SDD400RS/BTAM",
    "2452": "Smart Dimmer rippleSHIELD - SDD400RS/BTAM",    
    "2704": "Strip Kit RGB - FLBP24V2RGB/BTAM",
    "2450": "Smart RGBTW LED strip controller - LT8915RTW/BTAM (single colour mode)",
    "2504": "Tunable White Strip Light - FLBP24VCCT/BTAM",
    "2550": "Smart RGBTW LED strip controller - LT8915RTW/BTAM (tunable white mode)",
    "2650": "Smart RGBTW LED strip controller - LT8915RTW/BTAM (RGBW mode)",
    "2750": "Smart RGBTW LED strip controller - LT8915RTW/BTAM (RGB mode)",
    "2850": "Smart RGBTW LED strip controller - LT8915RTW/BTAM (RGBTW mode)",
}

# Unified model capability truth.
MODEL_CAPABILITIES: Dict[str, Dict[str, Any]] = {
    "0151": {"supports_ac": True},
    "0102": {
        "is_gateway": True,
        "supports_local_inventory_53216": True,
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "0111": {
        "is_gateway": True,
        "supports_local_inventory_53216": False,
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },    
    "0107": {
        "is_light": False,
        "is_switch": True,
        "switch_type": "outlet",
        "supports_onoff": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": True,
        "supports_cover": False,
    },
    "0208": {
        "is_light": False,
        "is_switch": True,
        "switch_type": "outlet",
        "supports_onoff": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": True,
        "supports_power_metering": True,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "1002": {
        "is_light": False,
        "is_switch": True,
        "switch_type": "switch",
        "supports_onoff": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": True,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "1102": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": True,
        "cover_type": "blind",
    },
    "2213": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2211": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2212": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2313": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2013": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2312": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2311": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2402": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2403": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2702": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": True,
        "supports_effects": True,
        "effect_command_encoding": "legacy",
        "effect_names": ["flash", "strobe", "fade", "smooth"],
        "color_runtime_encoding": "legacy_brightness_only",
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "3010": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_contact_sensor": True,
        "contact_sensor_type": "inverted_door",
        "post_add_mode_selection": CONTACT_POST_ADD_MODE_SELECTION,
    },
    "3011": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_contact_sensor": True,
        "contact_sensor_type": "standard_contact",
    },
    "3001": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_sensor": True,
        "supports_motion_sensor": True,
        "supports_photocell_sensor": False,
        "supports_hold_time": True,
        "supports_brightness_threshold": True,
        "brightness_threshold_options": ["Dark", "Night", "Evening", "Dusk", "Day"],
        "supports_motion_sensitivity": True,
        "motion_sensitivity_options": ["Low", "Medium", "High"],
    },
    "3002": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_sensor": True,
        "supports_motion_sensor": True,
        "supports_photocell_sensor": True,
        "supports_hold_time": True,
        "supports_brightness_threshold": True,
        "brightness_threshold_options": ["Dark", "Night", "Evening", "Dusk", "Day"],
        "supports_motion_sensitivity": True,
        "motion_sensitivity_options": ["Low", "Medium", "High"],
    },
    "3012": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_contact_sensor": True,
        "contact_sensor_type": "pulse_value_04",
    },
    "2113": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
        "supports_timer": True,
        "timer_modes": ["timer", "override"],
    },
    "5715": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": True,
        "is_fan": True,
        "supports_fan_light": True,
        "supports_fan_timer": True,
        "supports_fan_sleep_config": True,
        "supports_fan_fade": True,
        "supports_fan_expected_result": True,
        "fan_light_color_temp_kelvin": {
            "warm": 2700,
            "white": 4000,
            "daylight": 6500,
        },
    },
    # Product type 6 / stype 15. Six discrete speeds, measured 2026-11-10 by
    # stepping the Pixie app through every position on four of these fans and
    # reading the device's own reports: speed N arrives as value byte N << 4,
    # i.e. 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, with 0x00 for off. The report
    # frame and the existing (value_byte >> 4) decode are identical to the
    # 5715's, so only the profile and the speed count were missing.
    #
    # No fan light: the module exposes no light channel, the gateway's device
    # record carries no `light_name` (the 5715's does) and the Pixie app shows
    # no light control for it.
    #
    # The app does offer 1/2/3 hour timers, but that is a coarser feature than
    # the 5715's minute-granularity sleep config and its command encoding is
    # unverified, so no timer or sleep capability is declared here.
    "0615": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": True,
        "is_fan": True,
        "fan_speed_count": 6,
        "force_disabled_capabilities": ["supports_fan_light"],
    },
    "0915": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": True,
        "is_fan": True,
        "supports_fan_timer": True,
        "supports_fan_sleep_config": True,
        "supports_fan_fade": True,
        "supports_fan_expected_result": True,
        # Earlier releases incorrectly copied 5715's fan-light capability.
        # Keep this correction when upgrading a persisted inventory snapshot.
        "force_disabled_capabilities": ["supports_fan_light"],
    },
    "2552": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_color_temp": True,
        "color_temp_min_kelvin": 3000,
        "color_temp_max_kelvin": 6500,
        "color_temp_cct_min": 0,
        "color_temp_cct_max": 255,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    # SDD400RS/BTAM reported as type/stype 2452 (same printed model as the 2552
    # entry above). Profiled here as brightness-only. This hardware may itself be
    # colour-temp capable like 2552 when paired with signal-controllable CCT
    # downlights; it was characterised against an installation where colour
    # temperature is fixed on the fixture (SAL S9041TC tri-colour switch) and the
    # dimmer only controls brightness. If a 2452 is later confirmed to drive CCT
    # over the rippleSHIELD signal, copy the colour-temp fields from 2552.
    "2452": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_switch_indicator_led": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "1217": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": True,
        "cover_type": "door",
        "supports_gate": True,
        "gate_doors": 2,
        "post_add_mode_selection": GATE_POST_ADD_MODE_SELECTION,
    },
    "1201": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": True,
        "cover_type": "door",
        "supports_gate": True,
        "gate_doors": 1,
        "post_add_mode_selection": GATE_POST_ADD_MODE_SELECTION,
    },
    "1202": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": True,
        "cover_type": "door",
        "supports_gate": True,
        "gate_doors": 1,
        "post_add_mode_selection": GATE_POST_ADD_MODE_SELECTION,
    },
    "1203": {
        "is_light": False,
        "is_switch": False,
        "supports_onoff": False,
        "supports_dimming": False,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": True,
        "cover_type": "door",
        "supports_gate": True,
        "gate_doors": 1,
        "post_add_mode_selection": GATE_POST_ADD_MODE_SELECTION,
    },
    "2704": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": True,
        "supports_effects": True,
        "effect_command_encoding": "template",
        "effect_names": ["flash", "strobe", "fade", "smooth"],
        "color_runtime_encoding": "tail_hue_extended",
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2449": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2450": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2504": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_color_temp": True,
        "color_temp_runtime_encoding": "tail_7bit_brightness",
        "color_temp_min_kelvin": 2700,
        "color_temp_max_kelvin": 6500,
        "color_temp_cct_min": 0,
        "color_temp_cct_max": 255,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2550": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": False,
        "supports_color_temp": True,
        "color_temp_runtime_encoding": "tail_7bit_brightness",
        "color_temp_min_kelvin": 3000,
        "color_temp_max_kelvin": 6500,
        "color_temp_cct_min": 0,
        "color_temp_cct_max": 255,
        "supports_effects": False,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2650": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": True,
        "supports_effects": True,
        "effect_command_encoding": "template",
        "effect_names": ["flash", "strobe", "fade", "smooth"],
        "color_runtime_encoding": "tail_hue_extended",
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2750": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": True,
        "supports_effects": True,
        "effect_command_encoding": "template",
        "effect_names": ["flash", "strobe", "fade", "smooth"],
        "color_runtime_encoding": "tail_hue_extended",
        "color_runtime_white_preferred_tail": 0x78,
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
    "2850": {
        "is_light": True,
        "is_switch": False,
        "supports_onoff": True,
        "supports_dimming": True,
        "supports_color": True,
        "supports_color_temp": True,
        "color_temp_runtime_encoding": "tail_7bit_brightness",
        "color_temp_min_kelvin": 3000,
        "color_temp_max_kelvin": 6500,
        "color_temp_cct_min": 0,
        "color_temp_cct_max": 255,
        "supports_effects": True,
        "effect_command_encoding": "template",
        "effect_names": ["flash", "strobe", "fade", "smooth"],
        "color_runtime_encoding": "tail_hue_extended",
        "combined_runtime_encoding": "rgb_effect_color_temp_tail",
        "supports_multi_channel": False,
        "supports_usb_subentity": False,
        "supports_cover": False,
    },
}


def coerce_fan_speed_count(value: Any) -> int:
    """Return a usable discrete speed count, falling back to the historic 9."""
    try:
        count = int(value)
    except (TypeError, ValueError):
        return DEFAULT_FAN_SPEED_COUNT
    return count if count > 0 else DEFAULT_FAN_SPEED_COUNT


def get_model_capabilities(model_no: str) -> Dict[str, Any]:
    """Return normalized capability flags for a model number."""
    caps = MODEL_CAPABILITIES.get(str(model_no), {})
    effect_command_encoding = str(caps.get("effect_command_encoding", ""))
    effect_names = [str(effect_name) for effect_name in caps.get("effect_names", [])]
    if not effect_names and effect_command_encoding in EFFECT_COMMAND_ENCODINGS:
        effect_names = list(EFFECT_COMMAND_ENCODINGS[effect_command_encoding].keys())
    is_switch = bool(caps.get("is_switch", False))
    supports_contact_sensor = bool(caps.get("supports_contact_sensor", False))
    return {
        "is_gateway": bool(caps.get("is_gateway", False)),
        "supports_local_inventory_53216": bool(caps.get("supports_local_inventory_53216", True)),
        "is_light": bool(caps.get("is_light", False)),
        "is_switch": is_switch,
        "switch_type": str(caps.get("switch_type", "switch" if is_switch else "")),
        "supports_onoff": bool(caps.get("supports_onoff", False)),
        "supports_switch_indicator_led": bool(caps.get("supports_switch_indicator_led", False)),
        "supports_dimming": bool(caps.get("supports_dimming", False)),
        "supports_color": bool(caps.get("supports_color", False)),
        "color_runtime_encoding": str(caps.get("color_runtime_encoding", "")),
        "color_runtime_white_preferred_tail": int(caps.get("color_runtime_white_preferred_tail", -1)),
        "supports_color_temp": bool(caps.get("supports_color_temp", False)),
        "color_temp_runtime_encoding": str(caps.get("color_temp_runtime_encoding", "")),
        "combined_runtime_encoding": str(caps.get("combined_runtime_encoding", "")),
        "color_temp_min_kelvin": int(caps.get("color_temp_min_kelvin", 0)),
        "color_temp_max_kelvin": int(caps.get("color_temp_max_kelvin", 0)),
        "color_temp_cct_min": int(caps.get("color_temp_cct_min", 0)),
        "color_temp_cct_max": int(caps.get("color_temp_cct_max", 255)),
        "supports_effects": bool(caps.get("supports_effects", False)),
        "effect_command_encoding": effect_command_encoding,
        "effect_names": effect_names,
        "supports_multi_channel": bool(caps.get("supports_multi_channel", False)),
        "supports_power_metering": bool(caps.get("supports_power_metering", False)),
        "supports_usb_subentity": bool(caps.get("supports_usb_subentity", False)),
        "supports_cover": bool(caps.get("supports_cover", False)),
        "cover_type": str(caps.get("cover_type", "")),
        "supports_sensor": bool(caps.get("supports_sensor", caps.get("supports_mode", False))),
        "supports_contact_sensor": supports_contact_sensor,
        "contact_sensor_type": str(caps.get("contact_sensor_type", "standard_contact" if supports_contact_sensor else "")),
        "supports_motion_sensor": bool(caps.get("supports_motion_sensor", False)),
        "supports_photocell_sensor": bool(caps.get("supports_photocell_sensor", False)),
        "supports_timer": bool(caps.get("supports_timer", False)),
        "is_fan": bool(caps.get("is_fan", False)),
        "supports_ac": bool(caps.get("supports_ac", False)),
        "fan_speed_count": coerce_fan_speed_count(caps.get("fan_speed_count")),
        "supports_fan_light": bool(caps.get("supports_fan_light", False)),
        "supports_fan_timer": bool(caps.get("supports_fan_timer", False)),
        "supports_fan_sleep_config": bool(caps.get("supports_fan_sleep_config", False)),
        "supports_fan_fade": bool(caps.get("supports_fan_fade", False)),
        "supports_fan_expected_result": bool(caps.get("supports_fan_expected_result", False)),
        "force_disabled_capabilities": [
            str(capability_name)
            for capability_name in caps.get("force_disabled_capabilities", [])
        ],
        "fan_light_color_temp_kelvin": {
            str(name): int(kelvin)
            for name, kelvin in dict(caps.get("fan_light_color_temp_kelvin") or {}).items()
        },
        "timer_modes": [str(mode) for mode in caps.get("timer_modes", [])],
        "supports_hold_time": bool(caps.get("supports_hold_time", False)),
        "supports_brightness_threshold": bool(caps.get("supports_brightness_threshold", False)),
        "brightness_threshold_options": [str(o) for o in caps.get("brightness_threshold_options", [])],
        "supports_motion_sensitivity": bool(caps.get("supports_motion_sensitivity", False)),
        "motion_sensitivity_options": [str(o) for o in caps.get("motion_sensitivity_options", [])],
        "supports_gate": bool(caps.get("supports_gate", False)),
        "gate_doors": int(caps.get("gate_doors", 0)),
        "post_add_mode_selection": dict(caps.get("post_add_mode_selection") or {}),
    }


def _int_or_none(value: Any) -> int | None:
    """Return an integer or None for optional firmware/profile values."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _identity_model_no(identity: Any) -> str:
    """Return the profile model number for a decoded advertisement identity."""
    model_no = str(getattr(identity, "model_no", "") or "")
    if model_no:
        return model_no
    try:
        return f"{int(getattr(identity, 'product_type')):02d}{int(getattr(identity, 'product_stype')):02d}"
    except (TypeError, ValueError):
        return ""


def get_post_add_mode_selection_for_identity(identity: Any) -> Dict[str, Any]:
    """Return the matching post-add mode-selection profile for an identity."""
    model_no = _identity_model_no(identity)
    firmware = _int_or_none(getattr(identity, "version", None))
    if not model_no or firmware is None:
        return {}
    profile = get_model_capabilities(model_no).get("post_add_mode_selection") or {}
    ranges = profile.get("firmware_ranges") or []
    for firmware_range in ranges:
        min_version = _int_or_none(firmware_range.get("min"))
        max_version = _int_or_none(firmware_range.get("max"))
        if min_version is not None and firmware < min_version:
            continue
        if max_version is not None and firmware > max_version:
            continue
        choices = [
            dict(choice)
            for choice in firmware_range.get("choices") or []
            if choice.get("value") and choice.get("command_body_hex") and choice.get("ack_prefix_hex")
        ]
        if not choices:
            continue
        default = str(profile.get("default") or choices[0]["value"])
        if default not in {str(choice["value"]) for choice in choices}:
            default = str(choices[0]["value"])
        return {
            "key": str(profile.get("key") or "mode"),
            "title": str(profile.get("title") or "Mode"),
            "default": default,
            "choices": choices,
            "firmware": firmware,
        }
    return {}


def get_post_add_mode_choice(selection: Dict[str, Any], value: str) -> Dict[str, Any]:
    """Return one selected post-add mode choice from a mode-selection profile."""
    selected = str(value or selection.get("default") or "")
    for choice in selection.get("choices") or []:
        if str(choice.get("value")) == selected:
            return dict(choice)
    return {}


def _cap(capabilities: Any, name: str, default: Any = None) -> Any:
    """Read a capability field from a DeviceCapabilities object or dict."""
    if isinstance(capabilities, dict):
        return capabilities.get(name, default)
    return getattr(capabilities, name, default)


def get_startup_config_refresh_specs_for_capabilities(capabilities: Any) -> list[Dict[str, Any]]:
    """Return startup/reload config refresh specs matching existing capabilities."""
    specs: list[Dict[str, Any]] = []
    for spec in STARTUP_CONFIG_REFRESH_SPECS:
        required = tuple(spec.get("match_capabilities") or ())
        any_required = tuple(spec.get("match_any_capabilities") or ())
        if required and not all(bool(_cap(capabilities, name, False)) for name in required):
            continue
        if any_required and not any(bool(_cap(capabilities, name, False)) for name in any_required):
            continue
        specs.append(dict(spec))
    return specs


def get_indicator_led_options(*, when_on: bool) -> list[str]:
    """Return HA-facing indicator LED choices for the selected load state."""
    values = INDICATOR_LED_ON_VALUES if when_on else INDICATOR_LED_OFF_VALUES
    return [INDICATOR_LED_OPTIONS[value] for value in values]


def indicator_led_value_to_option(value: int | None) -> Optional[str]:
    """Map a device indicator LED value to a HA-facing option."""
    if value is None:
        return None
    return INDICATOR_LED_OPTIONS.get(int(value))


def indicator_led_option_to_value(option: str, *, when_on: bool) -> Optional[int]:
    """Map a HA-facing indicator LED option to a device value."""
    allowed = INDICATOR_LED_ON_VALUES if when_on else INDICATOR_LED_OFF_VALUES
    normalized = str(option or "").strip().lower()
    for value in allowed:
        if INDICATOR_LED_OPTIONS[value] == normalized:
            return value
    return None


def get_supported_sensor_mode_values_for_capabilities(capabilities: Any) -> list[int]:
    """Return supported normalized sensor mode values for capabilities."""
    if not _cap(capabilities, "supports_sensor", False):
        return []

    mode_values = [0]
    if _cap(capabilities, "supports_motion_sensor", False):
        mode_values.append(1)
    if _cap(capabilities, "supports_photocell_sensor", False):
        mode_values.append(2)
    return mode_values


def get_sensor_select_options_for_capabilities(capabilities: Any) -> list[str]:
    """Return ordered HA-facing select options for sensor-capable capabilities."""
    if not _cap(capabilities, "supports_sensor", False):
        return []

    options: list[str] = []
    if _cap(capabilities, "supports_motion_sensor", False):
        options.append("motion")
    if _cap(capabilities, "supports_photocell_sensor", False):
        options.append("photocell")
    options.append("switch")
    return options


def sensor_mode_value_to_option_for_capabilities(capabilities: Any, mode_value: int) -> Optional[str]:
    """Map a normalized sensor mode value into a HA-facing option string."""
    if not _cap(capabilities, "supports_sensor", False):
        return None
    if mode_value == 1 and _cap(capabilities, "supports_motion_sensor", False):
        return "motion"
    if mode_value == 2 and _cap(capabilities, "supports_photocell_sensor", False):
        return "photocell"
    if mode_value == 0:
        return "switch"
    return None


def sensor_option_to_mode_value_for_capabilities(capabilities: Any, option: str) -> Optional[int]:
    """Map a HA-facing sensor option into a normalized mode value."""
    if not _cap(capabilities, "supports_sensor", False):
        return None

    normalized = str(option or "").strip().lower()
    if normalized == "motion" and _cap(capabilities, "supports_motion_sensor", False):
        return 1
    if normalized == "photocell" and _cap(capabilities, "supports_photocell_sensor", False):
        return 2
    if normalized == "switch":
        return 0
    return None


def get_timer_select_options_for_capabilities(capabilities: Any) -> list[str]:
    """Return ordered HA-facing select options for timer-capable capabilities."""
    if not _cap(capabilities, "supports_timer", False):
        return []
    return list(_cap(capabilities, "timer_modes", []) or [])


def timer_mode_value_to_option(mode_value: int) -> Optional[str]:
    """Map a timer mode int value (1=timer, 2=override) into a HA-facing option string."""
    if mode_value == 1:
        return "timer"
    if mode_value == 2:
        return "override"
    return None


def timer_option_to_mode_value(option: str) -> Optional[int]:
    """Map a HA-facing timer option string into the int mode value."""
    normalized = str(option or "").strip().lower()
    if normalized == "timer":
        return 1
    if normalized == "override":
        return 2
    return None


# Static cover mapping used by local press-command control.
# Users can edit this manually to match app button layout.
#
# `position` is the panel position (1..9) configured in the app.
# Runtime command byte sent in c16969 is (position - 1).
#
# Default requested mapping:
# - position 2 -> up/open
# - position 5 -> stop
# - position 8 -> down/close
COVER_ACTION_TO_POSITION_DEFAULT = {
    "open": 2,
    "up": 2,
    "stop": 5,
    "close": 8,
    "down": 8,
}

# Optional manual tilt-action mapping.
COVER_TILT_ACTION_TO_POSITION_DEFAULT: Dict[str, int] = {}


def cover_action_to_position(action: str, mapping: Optional[Dict[str, int]] = None) -> Optional[int]:
    """Resolve a cover action name into a configured button position.

    This is intentionally static/user-editable for now.
    """
    if not action:
        return None
    source = mapping or COVER_ACTION_TO_POSITION_DEFAULT
    return source.get(str(action).strip().lower())


def cover_tilt_action_to_position(
    action: str,
    mapping: Optional[Dict[str, int]] = None,
) -> Optional[int]:
    """Resolve a tilt action name into a configured button position."""
    if not action:
        return None
    source = mapping or COVER_TILT_ACTION_TO_POSITION_DEFAULT
    return source.get(str(action).strip().lower())


def resolve_cover_command_position(
    action: str,
    action_mapping: Optional[Dict[str, int]] = None,
    tilt_mapping: Optional[Dict[str, int]] = None,
) -> Optional[int]:
    """Resolve a Home Assistant cover action into a configured app button position."""
    normalized = str(action or "").strip().lower().replace("-", "_")

    if normalized in {"open_tilt", "close_tilt", "stop_tilt"}:
        return cover_tilt_action_to_position(normalized, tilt_mapping)

    return cover_action_to_position(normalized, action_mapping)


# Decoder modes are intentionally small/explicit.
MODE_RAW = "raw"
MODE_BRIGHTNESS = "brightness"
MODE_COLOR_EFFECT = "color_effect"
MODE_TUNABLE_WHITE = "tunable_white"
MODE_DUAL_CHANNEL = "dual_channel"
MODE_PLUG_WITH_USB = "plug_with_usb"
MODE_SENSOR_CONTROLLER = "sensor_controller"
MODE_CONTACT_SENSOR = "contact_sensor"
MODE_TIMER_SWITCH = "timer_switch"
MODE_GATE = "gate"

GATE_STATE_OPEN = "open"
GATE_STATE_CLOSED = "closed"
GATE_STATE_OPENING = "opening"
GATE_STATE_CLOSING = "closing"
GATE_STATE_PAUSED = "paused"
GATE_STATE_FAULT = "fault"


def _gate_position_raw_to_percent(position_raw: int) -> int:
    """Convert a 0..1000 gate position value into HA's 0..100 percent scale."""
    return max(0, min(100, int(round(position_raw / 10.0))))


def _gate_percent_to_position_raw(position_percent: int) -> int:
    """Convert HA's 0..100 percent scale back to the gate's 0..1000 scale."""
    return max(0, min(1000, int(position_percent) * 10))


def _gate_bucket_to_percent(bucket: int) -> int:
    """Convert the coarse 0x0..0xa nibble position bucket into percent."""
    return max(0, min(100, int(bucket) * 10))


def _quantize_gate_percent_to_bucket(position_percent: int) -> int:
    """Quantize a percent value to the device's visible 10% reporting buckets."""
    bounded = max(0, min(100, int(position_percent)))
    return max(0, min(100, int(round(bounded / 10.0)) * 10))


def gate_endpoint_count_for_capabilities(capabilities: Any) -> int:
    """Return how many HA gate entities should be exposed for capabilities."""
    if not _cap(capabilities, "supports_gate", False):
        return 0
    return max(1, int(_cap(capabilities, "gate_doors", 0) or 1))


def decode_gate_state_byte(door_index: int, value_byte: int, capabilities: Any = None) -> Dict[str, Any]:
    """Decode one gate door state byte using only medium/high-confidence mappings.

    Unknown or low-confidence bytes remain undecoded so callers can preserve the
    raw state and log additional context without forcing a wrong interpretation.
    """
    door_index = int(door_index)
    value_byte = int(value_byte) & 0xFF
    result: Dict[str, Any] = {
        "mode": MODE_GATE,
        "door_index": door_index,
        "value_byte": value_byte,
        "known": False,
        "state": None,
        "position_percent": None,
        "moving": False,
        "direction": None,
        "next_action": None,
        "fault": False,
        "fault_code": None,
        "sensor_closed": None,
    }

    closed_aliases = {0x06, 0x0E}
    open_aliases = {0xA0, 0xA8}

    if value_byte in closed_aliases:
        result.update(
            known=True,
            state=GATE_STATE_CLOSED,
            position_percent=0,
            next_action="open",
            sensor_closed=True,
        )
        return result

    if value_byte in open_aliases:
        result.update(
            known=True,
            state=GATE_STATE_OPEN,
            position_percent=100,
            next_action="close",
            sensor_closed=False,
        )
        return result

    if value_byte == 0xEE:
        result.update(
            known=True,
            state=GATE_STATE_FAULT,
            fault=True,
            fault_code="exception",
        )
        return result

    if value_byte == 0xDA:
        result.update(
            known=True,
            state=GATE_STATE_FAULT,
            fault=True,
            fault_code="close_timeout",
        )
        return result

    bucket = (value_byte >> 4) & 0x0F
    low = value_byte & 0x0F
    if value_byte == 0xE6:
        result.update(
            known=True,
            state=GATE_STATE_FAULT,
            fault=True,
            fault_code="open_sensor_still_closed",
            sensor_closed=True,
        )
        return result

    if value_byte == 0xD2:
        result.update(
            known=True,
            state=GATE_STATE_FAULT,
            fault=True,
            fault_code="close_sensor_still_open",
            sensor_closed=False,
        )
        return result

    if low == 0x03 and 0x01 <= bucket <= 0x09:
        result.update(
            known=True,
            state=GATE_STATE_OPENING,
            position_percent=_gate_bucket_to_percent(bucket),
            moving=True,
            direction=GATE_STATE_OPENING,
            next_action="stop",
            sensor_closed=False,
        )
        return result

    if low == 0x01 and 0x01 <= bucket <= 0x09:
        result.update(
            known=True,
            state=GATE_STATE_CLOSING,
            position_percent=_gate_bucket_to_percent(bucket),
            moving=True,
            direction=GATE_STATE_CLOSING,
            next_action="stop",
            sensor_closed=False,
        )
        return result

    if low in {0x00, 0x02} and 0x01 <= bucket <= 0x09:
        result.update(
            known=True,
            state=GATE_STATE_PAUSED,
            position_percent=_gate_bucket_to_percent(bucket),
            next_action="close",
            sensor_closed=False,
        )
        return result

    if low == 0x0B and 0x01 <= bucket <= 0x09:
        result.update(
            known=True,
            state=GATE_STATE_OPENING,
            position_percent=_gate_bucket_to_percent(bucket),
            moving=True,
            direction=GATE_STATE_OPENING,
            next_action="stop",
            sensor_closed=False,
        )
        return result

    if low == 0x09 and 0x01 <= bucket <= 0x0A:
        result.update(
            known=True,
            state=GATE_STATE_CLOSING,
            position_percent=_gate_bucket_to_percent(bucket),
            moving=True,
            direction=GATE_STATE_CLOSING,
            next_action="stop",
            sensor_closed=False,
        )
        return result

    if low in {0x08, 0x0A} and 0x01 <= bucket <= 0x09:
        result.update(
            known=True,
            state=GATE_STATE_PAUSED,
            position_percent=_gate_bucket_to_percent(bucket),
            next_action="close",
            sensor_closed=False,
        )
        return result

    return result


def decode_gate_command_reply(
    door_index: int,
    state_byte: int,
    position_raw: int,
    runtime_ms: int,
    capabilities: Any = None,
) -> Dict[str, Any]:
    """Decode the richer d36969 gate reply into the canonical gate model."""
    result = decode_gate_state_byte(door_index, state_byte, capabilities)
    result.update(
        door_index=int(door_index),
        value_byte=int(state_byte) & 0xFF,
        position_raw=max(0, int(position_raw)),
        runtime_ms=max(0, int(runtime_ms)),
        source_kind="gate_command_reply",
    )

    if state_byte in {0x07, 0x0F}:
        result.update(
            known=True,
            state=GATE_STATE_OPENING,
            moving=True,
            direction=GATE_STATE_OPENING,
            next_action="stop",
            sensor_closed=True,
        )
    elif state_byte in {0xA1, 0xA9}:
        result.update(
            known=True,
            state=GATE_STATE_CLOSING,
            moving=True,
            direction=GATE_STATE_CLOSING,
            next_action="stop",
            sensor_closed=False,
        )

    if result.get("known"):
        result["position_percent"] = _gate_position_raw_to_percent(position_raw)

    return result


def gate_can_run_action(decoded_state: Optional[Dict[str, Any]], action: str) -> bool:
    """Return whether a gate action is allowed for the current decoded state."""
    normalized = str(action or "").strip().lower()
    if normalized not in {"open", "close", "stop"}:
        return False

    if not isinstance(decoded_state, dict):
        return normalized in {"open", "close"}

    state = decoded_state.get("state")
    known = bool(decoded_state.get("known"))
    fault = bool(decoded_state.get("fault"))

    if normalized == "stop":
        return state in {GATE_STATE_OPENING, GATE_STATE_CLOSING}

    if fault:
        return normalized in {"open", "close"}

    if not known:
        return normalized in {"open", "close"}

    if state == GATE_STATE_CLOSED:
        return normalized == "open"
    if state == GATE_STATE_OPEN:
        return normalized == "close"
    if state in {GATE_STATE_OPENING, GATE_STATE_CLOSING}:
        return False
    if state == GATE_STATE_PAUSED:
        return normalized in {"open", "close"}

    return False


def build_gate_motion_plan(decoded_state: Optional[Dict[str, Any]], started_ms: int) -> Optional[Dict[str, Any]]:
    """Build an interpolation plan from a gate reply or decoded motion state."""
    if not isinstance(decoded_state, dict) or not decoded_state.get("known"):
        return None

    state = decoded_state.get("state")
    if state not in {GATE_STATE_OPENING, GATE_STATE_CLOSING}:
        return None

    position_raw = decoded_state.get("position_raw")
    runtime_ms = decoded_state.get("runtime_ms")
    if not isinstance(position_raw, int) or not isinstance(runtime_ms, int) or runtime_ms <= 0:
        return None

    target_position_raw = 1000 if state == GATE_STATE_OPENING else 0
    if position_raw == target_position_raw:
        return None

    return {
        "state": state,
        "source": "reply",
        "started_ms": int(started_ms),
        "duration_ms": int(runtime_ms),
        "start_position_raw": max(0, min(1000, int(position_raw))),
        "target_position_raw": target_position_raw,
    }


def build_gate_motion_plan_from_learned_duration(
    decoded_state: Optional[Dict[str, Any]],
    started_ms: int,
    learned_duration_ms: Optional[int],
) -> Optional[Dict[str, Any]]:
    """Build an interpolation plan from a coarse gate update and learned duration."""
    if not isinstance(decoded_state, dict) or not decoded_state.get("known"):
        return None
    if not isinstance(learned_duration_ms, int) or learned_duration_ms <= 0:
        return None

    state = decoded_state.get("state")
    position_percent = decoded_state.get("position_percent")
    if state not in {GATE_STATE_OPENING, GATE_STATE_CLOSING} or not isinstance(position_percent, int):
        return None

    current_position_raw = _gate_percent_to_position_raw(position_percent)
    if state == GATE_STATE_OPENING:
        target_position_raw = 1000
        remaining_fraction = max(0.0, min(1.0, (100 - position_percent) / 100.0))
    else:
        target_position_raw = 0
        remaining_fraction = max(0.0, min(1.0, position_percent / 100.0))

    remaining_ms = int(round(learned_duration_ms * remaining_fraction))
    if remaining_ms <= 0 or current_position_raw == target_position_raw:
        return None

    return {
        "state": state,
        "source": "learned_duration",
        "started_ms": int(started_ms),
        "duration_ms": remaining_ms,
        "start_position_raw": current_position_raw,
        "target_position_raw": target_position_raw,
    }


def sync_gate_motion_plan(
    existing_plan: Optional[Dict[str, Any]],
    decoded_state: Optional[Dict[str, Any]],
    updated_ms: int,
) -> Optional[Dict[str, Any]]:
    """Reconcile an interpolation plan with a newer known gate update."""
    if not isinstance(decoded_state, dict) or not decoded_state.get("known"):
        return existing_plan if isinstance(existing_plan, dict) else None

    state = decoded_state.get("state")
    if state not in {GATE_STATE_OPENING, GATE_STATE_CLOSING}:
        return None

    fresh_plan = build_gate_motion_plan(decoded_state, updated_ms)
    if fresh_plan is not None:
        return fresh_plan

    if not isinstance(existing_plan, dict):
        return None

    start_position_raw = existing_plan.get("start_position_raw")
    target_position_raw = existing_plan.get("target_position_raw")
    duration_ms = existing_plan.get("duration_ms")
    position_percent = decoded_state.get("position_percent")
    if (
        not isinstance(start_position_raw, int)
        or not isinstance(target_position_raw, int)
        or not isinstance(duration_ms, int)
        or duration_ms <= 0
        or not isinstance(position_percent, int)
    ):
        return None

    current_position_raw = _gate_percent_to_position_raw(position_percent)
    if is_stale_gate_motion_progress_update(existing_plan, decoded_state, updated_ms):
        return existing_plan

    total_distance = abs(target_position_raw - start_position_raw)
    if total_distance == 0:
        return None

    remaining_distance = abs(target_position_raw - current_position_raw)
    if remaining_distance == 0:
        return None

    speed_raw_per_ms = total_distance / float(duration_ms)
    if speed_raw_per_ms <= 0:
        return None

    remaining_ms = int(round(remaining_distance / speed_raw_per_ms))
    if remaining_ms <= 0:
        return None

    return {
        "state": state,
        "source": existing_plan.get("source") if isinstance(existing_plan.get("source"), str) else "reply",
        "started_ms": int(updated_ms),
        "duration_ms": remaining_ms,
        "start_position_raw": current_position_raw,
        "target_position_raw": target_position_raw,
    }


def is_stale_gate_motion_progress_update(
    existing_plan: Optional[Dict[str, Any]],
    decoded_state: Optional[Dict[str, Any]],
    updated_ms: int,
    *,
    max_backwards_percent: int = 10,
) -> bool:
    """Return whether a coarse moving update only pulls interpolation backwards."""
    if not isinstance(existing_plan, dict) or not isinstance(decoded_state, dict):
        return False
    if not decoded_state.get("known"):
        return False

    state = decoded_state.get("state")
    if state not in {GATE_STATE_OPENING, GATE_STATE_CLOSING}:
        return False
    if existing_plan.get("state") != state:
        return False

    position_percent = decoded_state.get("position_percent")
    if not isinstance(position_percent, int):
        return False

    current_estimate_raw = estimate_gate_motion_position_raw(existing_plan, updated_ms)
    if not isinstance(current_estimate_raw, int):
        return False

    estimate_percent = _quantize_gate_percent_to_bucket(_gate_position_raw_to_percent(current_estimate_raw))
    incoming_percent = _quantize_gate_percent_to_bucket(position_percent)
    stale_backwards_percent = max(0, int(max_backwards_percent))
    if stale_backwards_percent <= 0:
        return False

    if state == GATE_STATE_OPENING:
        backwards_delta = estimate_percent - incoming_percent
    else:
        backwards_delta = incoming_percent - estimate_percent
    return 0 < backwards_delta <= stale_backwards_percent


def estimate_gate_motion_position_raw(plan: Optional[Dict[str, Any]], now_ms: int) -> Optional[int]:
    """Estimate current gate position raw value from an active motion plan."""
    if not isinstance(plan, dict):
        return None

    start_position_raw = plan.get("start_position_raw")
    target_position_raw = plan.get("target_position_raw")
    duration_ms = plan.get("duration_ms")
    started_ms = plan.get("started_ms")
    if (
        not isinstance(start_position_raw, int)
        or not isinstance(target_position_raw, int)
        or not isinstance(duration_ms, int)
        or not isinstance(started_ms, int)
    ):
        return None

    if duration_ms <= 0:
        return max(0, min(1000, target_position_raw))

    elapsed_ms = max(0, min(int(now_ms) - started_ms, duration_ms))
    delta_raw = target_position_raw - start_position_raw
    estimated_raw = start_position_raw + int(round(delta_raw * (elapsed_ms / float(duration_ms))))
    return max(0, min(1000, estimated_raw))


def estimate_gate_motion_position_percent(plan: Optional[Dict[str, Any]], now_ms: int) -> Optional[int]:
    """Estimate current gate position percent from an active motion plan."""
    estimated_raw = estimate_gate_motion_position_raw(plan, now_ms)
    if estimated_raw is None:
        return None
    return _quantize_gate_percent_to_bucket(_gate_position_raw_to_percent(estimated_raw))

def _decode_mode_from_capabilities(capabilities: Any) -> str:
    """Resolve value-byte decoding mode from the model capability flags.

    Precedence matters here: USB and multi-channel devices also support on/off,
    but their value-byte encoding is more specific than plain relay semantics.
    """
    if _cap(capabilities, "is_fan", False):
        return "fan"
    if _cap(capabilities, "supports_gate", False):
        return MODE_GATE
    if _cap(capabilities, "supports_timer", False):
        return MODE_TIMER_SWITCH
    if _cap(capabilities, "supports_sensor", False):
        return MODE_SENSOR_CONTROLLER
    if _cap(capabilities, "supports_contact_sensor", False):
        return MODE_CONTACT_SENSOR
    if _cap(capabilities, "supports_usb_subentity", False):
        return MODE_PLUG_WITH_USB
    if _cap(capabilities, "supports_multi_channel", False):
        return MODE_DUAL_CHANNEL
    if _cap(capabilities, "combined_runtime_encoding", ""):
        return MODE_COLOR_EFFECT
    if _cap(capabilities, "color_runtime_encoding", ""):
        return MODE_COLOR_EFFECT
    if _cap(capabilities, "supports_color_temp", False):
        return MODE_TUNABLE_WHITE
    if _cap(capabilities, "supports_dimming", False):
        return MODE_BRIGHTNESS
    return MODE_RAW


def decode_value_byte_for_capabilities(capabilities: Any, value_byte: int) -> Dict[str, Any]:
    """Decode value byte using capability-derived device semantics.

    Returns a dict with at least:
    - mode
    - value_byte
    and optionally inferred semantic fields.
    """
    mode = _decode_mode_from_capabilities(capabilities)
    result: Dict[str, Any] = {
        "mode": mode,
        "value_byte": value_byte,
    }

    if mode == MODE_BRIGHTNESS:
        result["brightness_0_100"] = value_byte
        result["is_on"] = value_byte > 0
        return result

    if mode == MODE_COLOR_EFFECT:
        encoding = _cap(capabilities, "color_runtime_encoding", "")
        if encoding == "tail_hue_extended":
            result["brightness_0_100"] = max(0, min(100, value_byte & 0x7F))
            result["is_on"] = (value_byte & 0x7F) > 0
            result["high_bit_set"] = bool(value_byte & 0x80)
        else:
            result["brightness_0_100"] = max(0, min(100, value_byte))
            result["is_on"] = value_byte > 0
            result["high_bit_set"] = False
        return result

    if mode == MODE_TUNABLE_WHITE:
        if _cap(capabilities, "color_temp_runtime_encoding", "") == "tail_7bit_brightness":
            brightness = value_byte & 0x7F
        else:
            brightness = value_byte - 0x80
        brightness = max(0, min(100, brightness))
        result["brightness_0_100"] = brightness
        result["is_on"] = brightness > 0
        return result

    if mode == MODE_DUAL_CHANNEL:
        # Bitmask inference: left/right are inferred from low bits.
        # This is intentionally simple and easy to adjust per model later.
        left_on = bool(value_byte & 0x01)
        right_on = bool(value_byte & 0x02)
        result["left_on"] = left_on
        result["right_on"] = right_on
        if left_on and right_on:
            result["channel_state"] = "both_on"
        elif left_on:
            result["channel_state"] = "left_on"
        elif right_on:
            result["channel_state"] = "right_on"
        else:
            result["channel_state"] = "both_off"
        return result

    if mode == MODE_PLUG_WITH_USB:
        # Derived from old integration websocket mapping:
        # 0c/0d -> usb off, 0e/0f -> usb on.
        # This corresponds to bit1 toggling USB state.
        result["main_relay_on"] = bool(value_byte & 0x01)
        result["usb_on"] = bool(value_byte & 0x02)
        return result

    if mode == MODE_TIMER_SWITCH:
        # Timer switch value_byte encoding (observed values):
        # 0x00 = off
        # 0x01 = timer mode on (seen when switching from override, longer durations)
        # 0x02 = override mode (light on, no timer)
        # 0x04 = timer mode on (normal turn-on, shorter durations)
        # 0x06 = timer restarting
        result["is_on"] = value_byte != 0
        if value_byte == 0x00:
            result["timer_mode"] = None
        elif value_byte == 0x02:
            result["timer_mode"] = "override"
        else:
            # Any other non-zero value (0x01, 0x04, 0x06, etc.) = timer mode on
            result["timer_mode"] = "timer"
        result["restarting"] = value_byte == 0x06
        return result

    if mode == MODE_SENSOR_CONTROLLER:
        # Sensor-controller bitfield:
        # - bit 0: relay/light state (1=on, 0=off)
        # - bit 1: motion event
        # - bit 2: motion mode
        # - bit 3: photocell mode
        sensor_mode = 0
        if _cap(capabilities, "supports_photocell_sensor", False) and (value_byte & 0x08):
            sensor_mode = 2
        elif _cap(capabilities, "supports_motion_sensor", False) and (value_byte & 0x04):
            sensor_mode = 1
        relay_on = bool(value_byte & 0x01)
        motion = bool(value_byte & 0x02) if _cap(capabilities, "supports_motion_sensor", False) else False
        result["mode_value"] = sensor_mode
        result["relay_on"] = relay_on
        result["motion"] = motion
        result["is_on"] = relay_on
        return result

    if mode == MODE_CONTACT_SENSOR:
        result["armed"] = value_byte in (0x04, 0x05)
        result["contact_active"] = value_byte == 0x04 if result["armed"] else None
        result["pulse_event"] = False
        result["is_on"] = bool(result["contact_active"]) if result["armed"] else False
        return result

    return result


def _hue_degrees_to_rgb(hue_degrees: int) -> list[int]:
    """Convert hue degrees to a saturated RGB color."""
    hue_fraction = (int(hue_degrees) % 360) / 360.0
    red, green, blue = colorsys.hsv_to_rgb(hue_fraction, 1.0, 1.0)
    return [
        max(0, min(255, round(red * 255))),
        max(0, min(255, round(green * 255))),
        max(0, min(255, round(blue * 255))),
    ]


def decode_color_runtime_state_for_capabilities(capabilities: Any, value_byte: int, tail_byte: int) -> Dict[str, Any]:
    """Decode compact runtime bytes for RGB strip families that report color/effects."""
    encoding = _cap(capabilities, "color_runtime_encoding", "")
    combined_encoding = _cap(capabilities, "combined_runtime_encoding", "")
    if not encoding and not combined_encoding:
        return {}

    tail = max(0, min(255, int(tail_byte)))
    value = max(0, min(255, int(value_byte)))

    if encoding == "legacy_brightness_only":
        brightness = max(0, min(100, value))
        return {
            "mode": MODE_COLOR_EFFECT,
            "brightness_0_100": brightness,
            "is_on": brightness > 0,
            "high_bit_set": False,
            "tail_byte": tail,
        }

    brightness = max(0, min(100, value & 0x7F))
    high_bit_set = bool(value & 0x80)

    if combined_encoding == "rgb_effect_color_temp_tail":
        is_cct_tail = (0xB5 <= tail <= 0xD4) or (tail == 0xB4 and high_bit_set)
        if is_cct_tail:
            cct = round(((tail - 0xB4) * 255) / (0xD4 - 0xB4))
            return {
                "mode": MODE_TUNABLE_WHITE,
                "brightness_0_100": brightness,
                "is_on": brightness > 0,
                "high_bit_set": high_bit_set,
                "tail_byte": tail,
                "cct": max(0, min(255, cct)),
                "effect": None,
            }
        combined_effect_map = {
            0xD5: "flash",
            0xDF: "strobe",
            0xE9: "smooth",
            0xF3: "fade",
        }
        if tail in combined_effect_map:
            return {
                "mode": MODE_COLOR_EFFECT,
                "brightness_0_100": brightness,
                "is_on": brightness > 0,
                "high_bit_set": high_bit_set,
                "tail_byte": tail,
                "effect": combined_effect_map[tail],
            }

    if tail == 0xFF:
        return {
            "mode": MODE_COLOR_EFFECT,
            "brightness_0_100": brightness,
            "is_on": brightness > 0,
            "high_bit_set": high_bit_set,
            "tail_byte": tail,
            "effect": None,
            "rgb": [255, 255, 255],
        }

    effect: str | None = None
    if tail >= 0xEC:
        effect = "fade"
    elif tail > 0xD9 or (tail == 0xD9 and high_bit_set):
        effect = "smooth"
    elif tail >= 0xC7:
        effect = "strobe"
    elif tail > 0xB4 or (tail == 0xB4 and high_bit_set):
        effect = "flash"

    decoded: Dict[str, Any] = {
        "mode": MODE_COLOR_EFFECT,
        "brightness_0_100": brightness,
        "is_on": brightness > 0,
        "high_bit_set": high_bit_set,
        "tail_byte": tail,
        "effect": effect,
    }

    if effect is None:
        hue_degrees = (tail * 2) % 360
        decoded["hue_degrees"] = hue_degrees
        decoded["rgb"] = _hue_degrees_to_rgb(hue_degrees)
        white_preferred_tail = int(_cap(capabilities, "color_runtime_white_preferred_tail", -1))
        if tail == white_preferred_tail:
            decoded["white_preferred_tail"] = True
            decoded["rgb"] = [255, 255, 255]

    return decoded


def decode_color_temp_runtime_state_for_capabilities(capabilities: Any, value_byte: int, tail_byte: int) -> Dict[str, Any]:
    """Decode compact runtime bytes for tunable-white/CCT devices."""
    encoding = _cap(capabilities, "color_temp_runtime_encoding", "")
    value = max(0, min(255, int(value_byte)))
    tail = max(0, min(255, int(tail_byte)))

    if encoding == "tail_7bit_brightness":
        brightness = max(0, min(100, value & 0x7F))
        cct = max(0, min(255, round((tail * 255) / 127))) if tail <= 0x7F else tail
    else:
        brightness = max(0, min(100, value - 0x80))
        cct = tail

    return {
        "mode": MODE_TUNABLE_WHITE,
        "brightness_0_100": brightness,
        "is_on": brightness > 0,
        "high_bit_set": bool(value & 0x80),
        "tail_byte": tail,
        "cct": cct,
    }


def decode_color_runtime_hue_for_capabilities(capabilities: Any, hue_value: Any) -> Dict[str, Any]:
    """Decode fallback onlineList hue values for RGB strips."""
    if _cap(capabilities, "color_runtime_encoding", "") != "tail_hue_extended":
        return {}

    try:
        hue = int(hue_value)
    except (TypeError, ValueError):
        return {}

    decoded: Dict[str, Any] = {
        "mode": MODE_COLOR_EFFECT,
        "effect": None,
    }

    if hue <= 360:
        hue_degrees = hue % 360
        decoded["hue_degrees"] = hue_degrees
        decoded["rgb"] = _hue_degrees_to_rgb(hue_degrees)
        return decoded

    if hue <= 397:
        decoded["effect"] = "flash"
    elif hue <= 434:
        decoded["effect"] = "strobe"
    elif hue <= 471:
        decoded["effect"] = "smooth"
    elif hue <= 508:
        decoded["effect"] = "fade"

    return decoded


def decode_contact_runtime_state(
    capabilities: Any,
    value_byte: int,
    tail_byte: int,
    *,
    prev_armed: Optional[bool] = None,
    prev_source: Optional[str] = None,
    allow_pulse: bool = True,
) -> Dict[str, Any]:
    """Decode contact-sensor runtime bytes from single bleData or bulk GwData."""
    if not _cap(capabilities, "supports_contact_sensor", False):
        return {}

    value = int(value_byte) & 0xFF
    tail = int(tail_byte) & 0xFF
    contact_sensor_type = str(_cap(capabilities, "contact_sensor_type", "standard_contact") or "standard_contact")

    if value == 0x01:
        return {
            "mode": MODE_CONTACT_SENSOR,
            "armed": False,
            "contact_active": None,
            "pulse_event": False,
            "is_on": False,
            "tail_byte": tail,
        }

    if contact_sensor_type == "pulse_value_04" and value == 0x04:
        return {
            "mode": MODE_CONTACT_SENSOR,
            "armed": True,
            "contact_active": True,
            "pulse_event": True,
            "is_on": True,
            "tail_byte": tail,
        }

    armed = value in (0x04, 0x05)
    if value == 0x05:
        # Pulse-mode packets do not self-identify "re-arm" vs "pulse" reliably.
        # Use the previous state, but do not treat:
        # - startup/bulk GwData snapshots
        # - the first hub ack after a local re-arm command
        # as pulse events.
        pulse_event = (
            allow_pulse
            and prev_armed is True
            and prev_source != "local_command_optimistic"
        )
        contact_active = True if pulse_event else False
    else:
        pulse_event = False
        contact_active = (value == 0x04) if armed else None

    return {
        "mode": MODE_CONTACT_SENSOR,
        "armed": armed,
        "contact_active": contact_active,
        "pulse_event": pulse_event,
        "is_on": bool(contact_active) if armed else False,
        "tail_byte": tail,
    }
