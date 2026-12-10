import json
from pathlib import Path

import pytest

from core.dispatcher import dispatch
from core.parser import parse_output
from core.validator import CocoOutput, validate_output
from simulation.mock_firmware import MockFirmware


def output(action="forward", *, intent="robot_control", target="robot", device="drive", parameters=None):
    return {"schema_version": "1.0", "intent": intent, "commands": [
        {"target": target, "device": device, "action": action, "parameters": parameters or {}}
    ], "response": "Mình sẽ thực hiện."}


@pytest.mark.parametrize("content", [
    '{"intent":"conversation","intent":"robot_control"}',
    '{"number":NaN}', '{"number":Infinity}', '[]', '{} trailing', '```json\n{}\n```', '{',
])
def test_parser_rejects_ambiguous_or_invalid_json(content):
    with pytest.raises(ValueError):
        parse_output(content)


@pytest.mark.parametrize("data", [
    output("open"), output(device="light"), output(intent="conversation"),
    output(intent="smart_home_control"), output(parameters={"distance_cm": -1}),
    output(parameters={"distance_cm": 101}), output(parameters={"distance_cm": True}),
    output(parameters={"distance_cm": float("nan")}), output(parameters={"speed": 100}),
    output("stop", parameters={"distance_cm": 1}), output("turn_left", parameters={"distance_cm": 1}),
    output("turn_right", parameters={"angle_deg": 181}),
    output("open", intent="smart_home_control", target="smart_home", device="light"),
    output("on", intent="smart_home_control", target="smart_home", device="door"),
    {**output(), "schema_version": "2.0"}, {**output(), "extra": "unexpected"},
    {**output(), "commands": []}, {**output(), "response": " "},
])
def test_bad_commands_never_reach_dispatch(data):
    firmware = MockFirmware()
    with pytest.raises((ValueError, Exception)):
        dispatch(validate_output(data), firmware)
    assert firmware.history == []


def test_whole_batch_registry_check_before_execution():
    data = output("on", intent="smart_home_control", target="smart_home", device="light")
    data["commands"].append({"target": "smart_home", "device": "fan", "action": "on",
                             "parameters": {"room": "bedroom"}})
    firmware = MockFirmware()
    with pytest.raises(ValueError, match="entire batch"):
        dispatch(validate_output(data), firmware)
    assert firmware.history == []


def test_dispatch_revalidates_mutated_command():
    validated = validate_output(output(parameters={"distance_cm": 5}))
    validated.commands[0].parameters["distance_cm"] = 999
    firmware = MockFirmware()
    with pytest.raises(Exception):
        dispatch(validated, firmware)
    assert not firmware.history


def test_baseline_has_45_unique_valid_cases():
    cases = json.loads((Path(__file__).resolve().parents[1] / "evaluation/test_cases.json").read_text())
    assert len(cases) == len({case["id"] for case in cases}) == 45
    for case in cases:
        validate_output({"schema_version": "1.0", **case["expected"], "response": "Expected"})
