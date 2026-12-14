# Communication topology and status

This note separates the route represented by the software simulation from intended physical transports. There are no documented wire formats, UART baud rates, pin assignments, checksums, MQTT topic contracts or retry/timeout rules in the current project context.

## Topology

| Path | Current software representation | Intended physical path | Physical status |
|---|---|---|---|
| Robot control | `MockFirmware` records a simulated route Mini-PC → STM32A and updates mock state | Mini-PC ↔ STM32A, proposed UART | UART dispatch is not enabled or verified |
| Smart-home control | `MockFirmware` records Mini-PC → ESP32-S3 → ESP32-C3 → STM32B and updates mock state | Mini-PC ↔ ESP32-S3; ESP32-S3 ↔ ESP32-C3 over Wi-Fi; ESP32-C3 ↔ STM32B over UART | Wi-Fi/UART dispatch is not enabled or verified |
| Dashboard/broker | No physical broker transport is established by the Python mock route | ESP32-S3 / ESP32-C3 ↔ MQTT broker and Node-RED | Planned; MQTT contract/integration not verified |
| Telemetry storage | Simulated device state exists in the Python workflow | Sensor/device data to InfluxDB | Planned; integration not verified |

The route recorded by mock firmware is a simulation trace, not evidence that the listed controllers communicated.

## Validation and transport boundary

LLM output is untrusted. The Python workflow parses and validates output, applies a semantic audit, then dispatches eligible commands to `MockFirmware`. The mock updates simulated state and returns a simulated ACK. The application does not currently perform physical UART or MQTT dispatch. Model-generated text is never a device ACK.

See [docs/architecture-map.md](../docs/architecture-map.md) for the source-level software path and [info.md](../info.md) for intended controller roles.

## Integration constraints

Before enabling physical communication, the project needs verified controller identities and an approved device registry, command/message contract, transport framing, error handling and ACK semantics. These are not specified here. Do not invent baud rates, pins, checksums, topics, retry counts or controller behavior from the topology diagram.

The STM32 identifier remains unresolved: project notes mention both STM32F103C6T8 and STM32F103C8T6. Confirm authoritative hardware evidence before firmware or protocol work.
