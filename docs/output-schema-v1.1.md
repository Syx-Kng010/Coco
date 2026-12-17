# Coco Output Schema v1.1

The production AI output contract is `config/coco_schema.json`. Local model output and deterministic local routing use the same parser, schema/business validator, Semantic Audit and MockFirmware dispatch path. Physical dispatch remains disabled; `Settings.execution_mode` only permits `simulation`.

## Output object

The top-level fields are exactly `schema_version`, `intent`, `commands`, and `response`. Version is `1.1`. Supported intents are `robot_control`, `smart_home_control`, `conversation`, `clarification`, and `unsupported`. Non-control intents require an empty command array. A command has exactly `device`, `action`, and `parameters`. `response` must be a nonempty string of at most 1,500 characters. Conversation may be naturally detailed; control acknowledgements stay short, and clarification/unsupported responses stay concise.

```json
{
  "schema_version": "1.1",
  "intent": "smart_home_control",
  "commands": [{"device": "door_servo", "action": "open", "parameters": {}}],
  "response": "Mình sẽ mở cửa trong mô phỏng."
}
```

Smart-home allowlist:

| Device | Actions | Parameters |
|---|---|---|
| `door_servo` | `open`, `close`, `set_angle` | `{}` for open/close; `{"angle": number}` for set_angle |
| `water_pump` | `turn_on`, `turn_off` | `{}` |

Sensors (`light_sensor`, `environment_sensor`, `tank_distance_sensor`, `door_distance_sensor`, `flow_sensor`) are read-only and cannot appear in commands. There is no fan or light actuator. The existing robot simulation remains available as `robot_control` with `device=drive` and its existing movement parameter limits; robot and smart-home commands cannot be mixed.

## Configured safety bounds

`door_servo.set_angle` is rejected until both `DOOR_SERVO_MIN_ANGLE` and `DOOR_SERVO_MAX_ANGLE` are configured. Those values are dynamically included in the schema sent to the local model and enforced again by Python. No servo limits are set in the repository because the physical servo bounds have not been supplied.

`water_pump.turn_on` is rejected by the dispatcher unless the MockFirmware receives an explicit `water_level_safe=True` assessment and a positive `WATER_PUMP_MAX_RUNTIME_SECONDS` setting. Missing, unavailable, or untrusted telemetry never becomes zero or an implicit safety confirmation. The mock auto-stops at the configured runtime limit. The repository has no real sensor source, threshold, pump timeout value, or physical firmware interlock; pump activation is not ready for real hardware. Firmware must independently enforce the safety check and runtime cap before physical use.

## Sensor telemetry (separate from AI output)

`config/sensor_telemetry_schema.json` defines the independent telemetry envelope. Each hardware sensor has `{value, status}`. `status` may be `ok`, `error`, `disconnected`, or `unavailable`; only `ok` may carry a number, while every other status requires `value: null`. Units and warning thresholds are intentionally unspecified. The mock initializes every sensor as unavailable with a null value.

```json
{
  "type": "sensor_telemetry",
  "sensors": {
    "light_sensor": {"value": null, "status": "unavailable"},
    "environment_sensor": {"value": null, "status": "unavailable"},
    "tank_distance_sensor": {"value": null, "status": "unavailable"},
    "door_distance_sensor": {"value": null, "status": "unavailable"},
    "flow_sensor": {"value": null, "status": "unavailable"}
  }
}
```

Validation order remains strict JSON parsing → JSON Schema → Pydantic/business rules → Semantic Audit against the request → complete batch preflight → MockFirmware execution. The dispatcher revalidates direct callers. Model output is never an ACK.

## Frozen evaluation data

`evaluation/test_cases.json` remains an unchanged v1.0 snapshot and is no longer a current-schema contract test; its expected outputs include the former `target` field and devices outside the current smart-home inventory. The 45-case data and expected values remain preserved. Do not compare v1.1 accuracy against that snapshot without an explicitly reviewed v1.1 evaluation set and criteria.
