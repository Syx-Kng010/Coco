from copy import deepcopy

from core.validator import Command


class MockFirmware:
    """Stateful acknowledgements; no physical I/O or autonomous movement."""

    def __init__(self, fail_devices=()):
        self.fail_devices = set(fail_devices)
        self.history = []
        self.state = {
            "robot": {"drive": "stop"},
            "smart_home": {
                "light:living_room": {"state": "off", "brightness_percent": 75},
                "light:bedroom": {"state": "off", "brightness_percent": 50},
                "fan:living_room": {"state": "off"},
                "door:living_room": {"state": "close"},
            },
        }

    def snapshot(self):
        return deepcopy(self.state)

    def supports(self, command: Command) -> bool:
        return command.target == "robot" or self.device_key(command) in self.state["smart_home"]

    @staticmethod
    def device_key(command):
        return f"{command.device}:{command.parameters.get('room', 'living_room')}"

    def execute(self, command: Command):
        if not self.supports(command):
            raise ValueError("Device not in simulation registry")
        route = ["Mini-PC", "STM32A"] if command.target == "robot" else [
            "Mini-PC", "ESP32-S3", "ESP32-C3", "STM32B"]
        result = {"status": "failed" if command.device in self.fail_devices else "success",
                  "simulated": True, "route": route, "command": command.model_dump()}
        self.history.append(result)
        if result["status"] == "success":
            if command.target == "robot":
                self.state["robot"]["drive"] = command.action
            else:
                self.state["smart_home"][self.device_key(command)]["state"] = command.action
        return result
