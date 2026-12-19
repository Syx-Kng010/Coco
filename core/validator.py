import json
from copy import deepcopy
from functools import lru_cache
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, model_validator

from config.hardware_safety import servo_angle_limits
from config.settings import ROOT

ROBOT_ACTIONS = {"forward", "backward", "turn_left", "turn_right", "stop"}
SMART_HOME_ACTIONS = {
    "door_servo": {"open", "close", "set_angle"},
    "water_pump": {"turn_on", "turn_off"},
    "main_light": {"turn_on", "turn_off"},
    "fan": {"turn_on", "turn_off"},
    "outlet": {"turn_on", "turn_off"},
    "auto_mode": {"turn_on", "turn_off"},
}


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    device: Literal["drive", "door_servo", "water_pump", "main_light", "fan", "outlet", "auto_mode"]
    action: Literal["forward", "backward", "turn_left", "turn_right", "stop",
                    "open", "close", "set_angle", "turn_on", "turn_off"]
    parameters: dict

    @model_validator(mode="after")
    def check_command(self):
        if self.device == "drive":
            if self.action not in ROBOT_ACTIONS:
                raise ValueError("Invalid robot device/action")
            allowed = {"distance_cm"} if self.action in {"forward", "backward"} else (
                {"angle_deg"} if self.action in {"turn_left", "turn_right"} else set())
            limits = {"distance_cm": 100, "angle_deg": 180}
            if set(self.parameters) - allowed:
                raise ValueError("Unsupported robot parameters")
            for key, value in self.parameters.items():
                if type(value) not in (int, float) or not 0 < value <= limits[key]:
                    raise ValueError("Movement exceeds simulation limits")
            return self

        if self.action not in SMART_HOME_ACTIONS[self.device]:
            raise ValueError("Invalid smart-home device/action")
        if self.device == "door_servo" and self.action == "set_angle":
            if set(self.parameters) != {"angle"}:
                raise ValueError("set_angle requires exactly parameters.angle")
            value = self.parameters["angle"]
            if type(value) not in (int, float):
                raise ValueError("Servo angle must be a number")
            limits = servo_angle_limits()
            if limits is None:
                raise ValueError("Servo angle limits are not configured")
            if not limits[0] <= value <= limits[1]:
                raise ValueError("Servo angle is outside configured limits")
        elif self.parameters:
            raise ValueError("This device/action does not accept parameters")
        return self


class CocoOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["1.1"]
    intent: Literal["conversation", "robot_control", "smart_home_control",
                    "clarification", "unsupported"]
    commands: list[Command] = Field(max_length=4)
    response: str = Field(min_length=1, max_length=1500)

    @model_validator(mode="after")
    def check_intent(self):
        control = self.intent in {"robot_control", "smart_home_control"}
        if control != bool(self.commands):
            raise ValueError("Control intent requires commands; other intents forbid commands")
        if self.intent == "robot_control" and any(command.device != "drive" for command in self.commands):
            raise ValueError("robot_control accepts only drive commands")
        if self.intent == "smart_home_control" and any(command.device not in SMART_HOME_ACTIONS for command in self.commands):
            raise ValueError("smart_home_control accepts only configured smart-home actuators")
        if not self.response.strip():
            raise ValueError("Response must not be blank")
        return self


@lru_cache(maxsize=1)
def _schema_template():
    return json.loads((ROOT / "config/coco_schema.json").read_text(encoding="utf-8"))


def load_schema():
    # Return a fresh object: inference narrows a per-request copy for fast-router fallback.
    schema = deepcopy(_schema_template())
    limits = servo_angle_limits()
    servo_branch = next(
        branch for branch in schema["properties"]["commands"]["items"]["oneOf"]
        if branch["properties"]["device"].get("const") == "door_servo"
        and branch["properties"]["action"].get("const") == "set_angle"
    )
    if limits is None:
        servo_branch["properties"]["action"]["enum"] = []
    else:
        angle = servo_branch["properties"]["parameters"]["properties"]["angle"]
        angle["minimum"], angle["maximum"] = limits
    return schema


def validate_output(data: dict) -> CocoOutput:
    Draft202012Validator(load_schema()).validate(data)
    return CocoOutput.model_validate(data)


def safe_output(response: str) -> dict:
    return CocoOutput(schema_version="1.1", intent="clarification", commands=[],
                      response=response).model_dump()
