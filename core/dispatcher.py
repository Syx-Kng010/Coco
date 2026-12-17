from core.validator import CocoOutput, validate_output
from simulation.mock_firmware import MockFirmware


def dispatch(output: CocoOutput, firmware: MockFirmware) -> list[dict]:
    # Validate the complete batch before any side effect, even for direct callers.
    output = validate_output(output.model_dump())
    if any(not firmware.supports(command) for command in output.commands):
        if any(command.device == "water_pump" and command.action == "turn_on" for command in output.commands):
            raise ValueError("Water pump start rejected: water-level safety is unconfirmed or runtime limit is not configured")
        raise ValueError("Unregistered simulation device/action; entire batch rejected")
    results = []
    for command in output.commands:
        result = firmware.execute(command)
        results.append(result)
        if result["status"] != "success":
            break
    return results
