from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from jsonschema import Draft202012Validator

ROBOT_ACTIONS = {"forward", "backward", "turn_left", "turn_right", "stop"}
ROOMS = {"living_room", "bedroom"}


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    target: Literal["robot", "smart_home"]
    device: Literal["drive", "light", "fan", "door"]
    action: Literal["forward", "backward", "turn_left", "turn_right", "stop",
                    "on", "off", "open", "close"]
    parameters: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_command(self):
        if self.target == "robot":
            if self.device != "drive" or self.action not in ROBOT_ACTIONS:
                raise ValueError("Invalid robot device/action")
            allowed = {"distance_cm"} if self.action in {"forward", "backward"} else (
                {"angle_deg"} if self.action in {"turn_left", "turn_right"} else set())
            limits = {"distance_cm": 100, "angle_deg": 180}
            for key, value in self.parameters.items():
                if key not in allowed or type(value) not in (int, float):
                    raise ValueError("Invalid movement parameter")
                if not 0 < value <= limits[key]:
                    raise ValueError("Movement exceeds simulation limits")
        else:
            allowed_actions = {"open", "close"} if self.device == "door" else {"on", "off"}
            if self.device == "drive" or self.action not in allowed_actions:
                raise ValueError("Invalid smart-home device/action")
            if set(self.parameters) - {"room"}:
                raise ValueError("Unsupported smart-home parameter")
            if "room" in self.parameters and self.parameters["room"] not in ROOMS:
                raise ValueError("Unknown room")
        return self


class CocoOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["1.0"]
    intent: Literal["conversation", "robot_control", "smart_home_control",
                    "clarification", "unsupported"]
    commands: list[Command] = Field(max_length=4)
    response: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def check_intent(self):
        control = self.intent in {"robot_control", "smart_home_control"}
        if control != bool(self.commands):
            raise ValueError("Control intent requires commands; other intents forbid commands")
        target = "robot" if self.intent == "robot_control" else "smart_home"
        if any(command.target != target for command in self.commands):
            raise ValueError("Commands must match the intent target")
        if not self.response.strip():
            raise ValueError("Response must not be blank")
        return self


def validate_output(data: dict) -> CocoOutput:
    # The checked-in schema is the sole wire contract; semantic checks follow it.
    Draft202012Validator(load_schema()).validate(data)
    return CocoOutput.model_validate(data)


def load_schema():
    import json
    from config.settings import ROOT
    return json.loads((ROOT / "config/coco_schema.json").read_text(encoding="utf-8"))


def safe_output(response: str) -> dict:
    return CocoOutput(schema_version="1.0", intent="clarification", commands=[],
                      response=response).model_dump()
