"""Play mode: any switch for the lit light counts, and targets are drawn per light."""

from __future__ import annotations

import pytest

from custom_components.switch_control.const import DOMAIN
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

ENTRE = "light.entre"
STUE = "light.stue"


async def panel(hass: HomeAssistant, name: str, buttons: dict[str, list[str]]) -> None:
    """One panel; buttons maps a button sensor to its outputs."""
    switches = []
    for sensor, outputs in buttons.items():
        hass.states.async_set(sensor, "off")
        switches.append({
            "name": sensor.split(".")[1], "sensor_entity_id": sensor, "output_entity_ids": outputs,
            "long_press_action": "none", "long_press_output_entity_ids": [],
            "double_press_action": "none", "double_press_output_entity_ids": [],
        })
    entry = MockConfigEntry(domain=DOMAIN, title=name, data={
        "name": name, "switch_count": len(switches), "switches": switches,
        "play_mode_enabled": True, "play_mode_rounds": 10, "play_mode_round_delay": 0,
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
async def house(hass: HomeAssistant):
    """Three switches for the Entré light on three panels, one for Stue; returns the game manager."""
    for service in ("turn_on", "turn_off"):
        hass.services.async_register("light", service, lambda call: None)
    await panel(hass, "Entre ved dør", {"binary_sensor.door": [ENTRE]})
    await panel(hass, "Entre ved værelse", {"binary_sensor.room": [ENTRE]})
    await panel(hass, "Entre mod stue", {"binary_sensor.hall": [ENTRE], "binary_sensor.living": [STUE]})
    return hass.data[DOMAIN]["play_mode_manager"]


async def press(hass: HomeAssistant, sensor: str) -> None:
    hass.states.async_set(sensor, "on")
    await hass.async_block_till_done()
    hass.states.async_set(sensor, "off")
    await hass.async_block_till_done()


async def start(hass: HomeAssistant, manager, lights: str) -> None:
    """Start a game, then make the round's target a switch for the given light."""
    await hass.services.async_call(DOMAIN, "start_play_mode", {"entity_id": "switch.entre_mod_stue_hall"}, blocking=True)
    await hass.async_block_till_done()
    manager._target_entity = next(e for e in manager._game_entities if e.output_entity_ids == [lights])


async def test_any_switch_for_the_lit_light_counts(hass: HomeAssistant, house) -> None:
    correct = async_capture_events(hass, f"{DOMAIN}_play_mode_correct_press")
    wrong = async_capture_events(hass, f"{DOMAIN}_play_mode_incorrect_press")
    await start(hass, house, ENTRE)
    target = house._target_entity.entity_id
    other = next(e.entity_id for e in house._game_entities
                 if e.output_entity_ids == [ENTRE] and e.entity_id != target)
    sensor = {"switch.entre_ved_dor_door": "binary_sensor.door", "switch.entre_ved_vaerelse_room": "binary_sensor.room",
              "switch.entre_mod_stue_hall": "binary_sensor.hall"}[other]
    await press(hass, sensor)
    assert len(correct) == 1 and not wrong
    assert correct[0].data["pressed_entity_id"] == other


async def test_a_switch_for_another_light_is_wrong(hass: HomeAssistant, house) -> None:
    correct = async_capture_events(hass, f"{DOMAIN}_play_mode_correct_press")
    wrong = async_capture_events(hass, f"{DOMAIN}_play_mode_incorrect_press")
    await start(hass, house, ENTRE)
    await press(hass, "binary_sensor.living")
    assert len(wrong) == 1 and not correct


async def test_next_target_is_another_light(hass: HomeAssistant, house) -> None:
    """With three Entré switches and one Stue switch, the light just found never comes straight back."""
    await start(hass, house, ENTRE)
    for _ in range(20):
        assert house._select_target_entity().output_entity_ids == [STUE]
    house._target_entity = next(e for e in house._game_entities if e.output_entity_ids == [STUE])
    for _ in range(20):
        assert house._select_target_entity().output_entity_ids == [ENTRE]
