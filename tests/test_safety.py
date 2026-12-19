import json
from pathlib import Path

import pytest

from core.dispatcher import dispatch
from core.parser import parse_output
from core.telemetry import validate_sensor_telemetry
from core.validator import validate_output
from simulation.mock_firmware import MockFirmware, SENSOR_NAMES


def output(action="forward", *, intent="robot_control", device="drive", parameters=None):
    return {"schema_version": "1.1", "intent": intent, "commands": [
        {"device": device, "action": action, "parameters": parameters if parameters is not None else {}}
    ], "response": "Mình sẽ thực hiện."}


def test_parser_rejects_ambiguous_or_invalid_json():
    for content in ('{"intent":"conversation","intent":"robot_control"}',
                    '{"number":NaN}', '{"number":Infinity}', '[]', '{} trailing',
                    '```json\n{}\n```', '{'):
        with pytest.raises(ValueError):
            parse_output(content)


@pytest.mark.parametrize("length", [200, 500, 1000, 1500])
def test_conversation_response_lengths_up_to_schema_limit_are_valid(length):
    data = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "x" * length}
    assert len(validate_output(data).response) == length


def test_conversation_response_over_schema_limit_is_rejected():
    data = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "x" * 1501}
    with pytest.raises(Exception):
        validate_output(data)


@pytest.mark.parametrize("intent", ["clarification", "unsupported"])
def test_noncontrol_intents_remain_valid_with_empty_commands(intent):
    data = {"schema_version": "1.1", "intent": intent, "commands": [], "response": "Coco cần bạn nói rõ hơn."}
    assert validate_output(data).intent == intent


@pytest.mark.parametrize("data", [
    output("open"),
    output("open", intent="smart_home_control", device="fan"),
    output("turn_on", intent="smart_home_control", device="light_sensor"),
    output("turn_on", intent="smart_home_control", device="door_servo"),
    output(intent="conversation"), output(intent="smart_home_control"),
    output(parameters={"distance_cm": -1}), output(parameters={"distance_cm": 101}),
    output(parameters={"distance_cm": True}), output(parameters={"speed": 100}),
    output("stop", parameters={"distance_cm": 1}), output("turn_left", parameters={"distance_cm": 1}),
    output("turn_right", parameters={"angle_deg": 181}),
    {**output(), "schema_version": "1.0"}, {**output(), "extra": "unexpected"},
    {**output(), "commands": [{"action": "forward", "parameters": {}}]},
    {**output(), "commands": [{"device": "drive", "parameters": {}}]},
    {**output(), "commands": [{"device": "drive", "action": "forward"}]},
    {**output(), "commands": [{"device": "drive", "action": "forward", "parameters": []}]},
    output("set_angle", intent="smart_home_control", device="door_servo", parameters={"angle": 10}),
])
def test_invalid_output_is_rejected_before_dispatch(data, monkeypatch):
    monkeypatch.delenv("DOOR_SERVO_MIN_ANGLE", raising=False)
    monkeypatch.delenv("DOOR_SERVO_MAX_ANGLE", raising=False)
    firmware = MockFirmware()
    with pytest.raises(Exception):
        validate_output(data)
    assert firmware.history == []


@pytest.mark.parametrize("action", ["open", "close"])
def test_door_servo_open_close_are_valid(action):
    data = output(action, intent="smart_home_control", device="door_servo")
    assert validate_output(data).commands[0].device == "door_servo"


def test_servo_angle_requires_configured_inclusive_bounds(monkeypatch):
    monkeypatch.setenv("DOOR_SERVO_MIN_ANGLE", "12")
    monkeypatch.setenv("DOOR_SERVO_MAX_ANGLE", "96")
    assert validate_output(output("set_angle", intent="smart_home_control", device="door_servo",
                                  parameters={"angle": 12})).commands[0].parameters == {"angle": 12}
    assert validate_output(output("set_angle", intent="smart_home_control", device="door_servo",
                                  parameters={"angle": 96})).commands[0].parameters == {"angle": 96}
    with pytest.raises(Exception):
        validate_output(output("set_angle", intent="smart_home_control", device="door_servo",
                               parameters={"angle": 97}))
    with pytest.raises(Exception):
        validate_output(output("set_angle", intent="smart_home_control", device="door_servo",
                               parameters={"angle": True}))


def test_pump_start_requires_explicit_safety_and_runtime_configuration():
    data = validate_output(output("turn_on", intent="smart_home_control", device="water_pump"))
    firmware = MockFirmware()
    with pytest.raises(ValueError, match="Water pump start rejected"):
        dispatch(data, firmware)
    assert firmware.history == []
    safe_firmware = MockFirmware(water_level_safe=True, pump_runtime_limit_seconds=3)
    assert dispatch(data, safe_firmware)[0]["status"] == "success"
    assert safe_firmware.snapshot()["smart_home"]["water_pump"]["state"] == "on"


def test_pump_turn_off_does_not_need_start_interlock():
    firmware = MockFirmware()
    result = dispatch(validate_output(output("turn_off", intent="smart_home_control", device="water_pump")), firmware)
    assert result[0]["status"] == "success"
    assert firmware.snapshot()["smart_home"]["water_pump"]["state"] == "off"


def test_safety_context_reports_missing_bounds_as_unconfigured(monkeypatch):
    monkeypatch.delenv("DOOR_SERVO_MIN_ANGLE", raising=False)
    monkeypatch.delenv("DOOR_SERVO_MAX_ANGLE", raising=False)
    monkeypatch.delenv("WATER_PUMP_MAX_RUNTIME_SECONDS", raising=False)
    firmware = MockFirmware()
    safety = firmware.safety_snapshot()
    assert safety["door_servo_angle_limits"] is None
    assert safety["water_level_safe"] is None
    assert safety["water_pump_max_runtime_seconds"] is None


def test_whole_batch_is_preflighted_before_execution():
    data = output("open", intent="smart_home_control", device="door_servo")
    data["commands"].append({"device": "water_pump", "action": "turn_on", "parameters": {}})
    firmware = MockFirmware()
    with pytest.raises(ValueError, match="Water pump start rejected"):
        dispatch(validate_output(data), firmware)
    assert firmware.history == []


def test_dispatch_revalidates_mutated_command():
    validated = validate_output(output(parameters={"distance_cm": 5}))
    validated.commands[0].parameters["distance_cm"] = 999
    firmware = MockFirmware()
    with pytest.raises(Exception):
        dispatch(validated, firmware)
    assert not firmware.history


def test_sensor_telemetry_supports_unavailable_null_without_zero_fill():
    telemetry = {"type": "sensor_telemetry", "sensors": {
        name: {"value": None, "status": "unavailable"} for name in SENSOR_NAMES}}
    assert validate_sensor_telemetry(telemetry) == telemetry
    firmware = MockFirmware()
    firmware.update_sensor_telemetry(telemetry)
    assert firmware.snapshot()["sensors"]["tank_distance_sensor"] == {"value": None, "status": "unavailable"}


@pytest.mark.parametrize("reading", [
    {"value": 0, "status": "unavailable"},
    {"value": None, "status": "ok"},
    {"value": True, "status": "ok"},
    {"value": 1, "status": "unknown"},
])
def test_invalid_sensor_reading_is_rejected(reading):
    telemetry = {"type": "sensor_telemetry", "sensors": {
        name: {"value": None, "status": "unavailable"} for name in SENSOR_NAMES}}
    telemetry["sensors"]["tank_distance_sensor"] = reading
    with pytest.raises(Exception):
        validate_sensor_telemetry(telemetry)


def test_fixed_v10_evaluation_artifact_is_preserved_as_historical():
    cases = json.loads((Path(__file__).resolve().parents[1] / "evaluation/test_cases.json").read_text())
    assert len(cases) == len({case["id"] for case in cases}) == 45
    assert all("target" in command for case in cases for command in case["expected"]["commands"])
