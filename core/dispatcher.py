from core.validator import CocoOutput, validate_output
from simulation.mock_firmware import MockFirmware


def dispatch(output: CocoOutput, firmware: MockFirmware) -> list[dict]:
    # Validate the complete batch before any side effect, even for direct callers.
    output = validate_output(output.model_dump())
    if any(not firmware.supports(command) for command in output.commands):
        raise ValueError("Unregistered simulation device; entire batch rejected")
    results = []
    for command in output.commands:
        result = firmware.execute(command)
        results.append(result)
        if result["status"] != "success":
            break
    return results
