"""Stateful simulated devices and telemetry; this module performs no physical I/O."""
from copy import deepcopy
from time import monotonic

from config.hardware_safety import pump_max_runtime_seconds, servo_angle_limits
from core.telemetry import validate_sensor_telemetry
from core.validator import Command

SENSOR_NAMES = (
    "light_sensor", "environment_sensor", "tank_distance_sensor",
    "door_distance_sensor", "flow_sensor",
)


class MockFirmware:
    def __init__(self, fail_devices=(), *, water_level_safe=None, pump_runtime_limit_seconds=None):
        self.fail_devices = set(fail_devices)
        self.history = []
        self.water_level_safe = water_level_safe
        self.pump_runtime_limit_seconds = (
            pump_max_runtime_seconds() if pump_runtime_limit_seconds is None else pump_runtime_limit_seconds
        )
        self._pump_started_at = None
        self.state = {
            "robot": {"drive": "stop"},
            "smart_home": {
                "door_servo": {"state": "closed", "angle": None},
                "water_pump": {"state": "off"},
                "main_light": {"state": "off"},
                "fan": {"state": "off"},
                "outlet": {"state": "off"},
                "auto_mode": {"state": "off"},
            },
            "sensors": {name: {"value": None, "status": "unavailable"} for name in SENSOR_NAMES},
        }

    def snapshot(self):
        self._expire_pump()
        return deepcopy(self.state)

    def update_sensor_telemetry(self, telemetry):
        validated = validate_sensor_telemetry(telemetry)
        self.state["sensors"] = deepcopy(validated["sensors"])

    def safety_snapshot(self):
        return {
            "door_servo_angle_limits": servo_angle_limits(),
            "water_level_safe": self.water_level_safe,
            "water_pump_max_runtime_seconds": self.pump_runtime_limit_seconds,
        }

    def supports(self, command: Command) -> bool:
        if command.device == "drive":
            return True
        if command.device in {"door_servo", "water_pump", "main_light", "fan", "outlet", "auto_mode"}:
            if command.device == "water_pump" and command.action == "turn_on":
                return self.water_level_safe is True and self.pump_runtime_limit_seconds is not None
            return True
        return False

    def _expire_pump(self):
        if self._pump_started_at is None or self.pump_runtime_limit_seconds is None:
            return
        if monotonic() - self._pump_started_at >= self.pump_runtime_limit_seconds:
            self.state["smart_home"]["water_pump"]["state"] = "off"
            self._pump_started_at = None
            self.history.append({"status": "safety_stopped", "simulated": True,
                                 "device": "water_pump", "reason": "configured_runtime_limit"})

    def execute(self, command: Command):
        self._expire_pump()
        if not self.supports(command):
            raise ValueError("Device/action unsupported or water-pump safety is not confirmed/configured")
        route = ["Mini-PC", "STM32A"] if command.device == "drive" else [
            "Mini-PC", "ESP32-S3", "ESP32-C3", "STM32B"]
        result = {"status": "failed" if command.device in self.fail_devices else "success",
                  "simulated": True, "route": route,
                  "command": command.model_dump()}
        self.history.append(result)
        if result["status"] != "success":
            return result
        if command.device == "drive":
            self.state["robot"]["drive"] = command.action
        elif command.device == "door_servo":
            servo = self.state["smart_home"]["door_servo"]
            if command.action in {"open", "close"}:
                servo["state"] = "open" if command.action == "open" else "closed"
            else:
                servo["state"] = "positioned"
                servo["angle"] = command.parameters["angle"]
        elif command.device == "water_pump":
            pump = self.state["smart_home"]["water_pump"]
            if command.action == "turn_on":
                pump["state"] = "on"
                self._pump_started_at = monotonic()
            else:
                pump["state"] = "off"
                self._pump_started_at = None
        elif command.device in {"main_light", "fan", "outlet", "auto_mode"}:
            self.state["smart_home"][command.device]["state"] = "on" if command.action == "turn_on" else "off"
        return result
