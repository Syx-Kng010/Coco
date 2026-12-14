# Coco hardware architecture: intended design

This document records the intended controller roles and data paths. It is not evidence that a hardware feature, transport, or integration is implemented. The current application state is summarized in [project_context.md](project_context.md); simulation and transport status is in [communication/README.md](communication/README.md).

## Intended system

Coco is designed as a local AI companion with voice interaction, request-driven vision, robot movement and smart-home interaction. The user initiates interactions; the intended camera behavior is on demand, not continuous. The intended system is local-first and may operate offline, while some future integrations (for example a broker or external information API) would require connectivity.

### Planned controllers and responsibilities

- **Mini-PC — Samsung Galaxy Z Flip5:** intended high-level coordinator for input, STT, local AI workflow, output validation, response/TTS and system state. It is not intended to pass raw model output directly to a controller.
- **STM32A:** intended low-level controller for robot peripherals and movement. It should execute only commands authorized by the higher-level workflow and report sensor/device state.
- **ESP32-S3:** intended robot communication gateway between the Mini-PC, robot controller, smart-home node and user dashboard. Its role is transport, not independent command decision-making.
- **ESP32-C3:** intended smart-home communication node between ESP32-S3, STM32B and the MQTT/broker side.
- **STM32B:** intended low-level smart-home controller for sensors and devices.

The proposed hardware paths are summarized below; none is asserted as a verified physical link:

```text
Robot:       Mini-PC ↔ STM32A
             Mini-PC ↔ ESP32-S3 ↔ ESP32-C3 ↔ STM32B : Smart home
Dashboard:   ESP32-S3 ↔ MQTT broker / Node-RED (planned)
Storage:     sensor/device data → InfluxDB (planned)
```

The design notes describe UART between Mini-PC and controllers, UART between ESP32-C3 and STM32B, and Wi-Fi between ESP32-S3 and ESP32-C3. MQTT is proposed for broker/dashboard connectivity. They do not specify a settled framing format, baud rate, pinout, checksum, retry policy or message schema.

## Intended Mini-PC workflow

The original design calls for microphone input and Whisper STT, optional YOLO-based vision only when requested, a local model workflow, validated structured output, optional TTS and later storage/integration services. The exact original Whisper model (`ggml-medium-q5_0.bin`), prompts and database details are historical design notes, not the current launcher configuration.

Any command that may affect hardware must be parsed and validated before dispatch. Controller responsibilities remain separate from AI decision-making. A controller must not treat arbitrary model text as an authorized command.

## Implemented and simulated state

The current Python workflow is simulation-first. Text or prerecorded WAV can enter the workflow; it can perform STT, local routing or LLM inference, parsing, schema/business validation and semantic audit. Eligible commands go to mock firmware and produce simulated state changes/ACKs. The Termux launcher uses local models, request-driven vision components and Piper TTS according to its configuration. See [project_context.md](project_context.md) and [README.md](README.md) for the dated verification snapshot and environment-specific defaults.

Physical UART/MQTT dispatch, verified controller firmware behavior, physical microphone/camera behavior, Node-RED and InfluxDB integration must not be inferred from this simulation or from this intended design.

## Unresolved hardware identity

The design notes identify STM32B as **STM32F103C6T8** and STM32A as **STM32F103C6T8**. Another project reference names **STM32F103C8T6**. This inconsistency remains unresolved. Verify the actual board markings and authoritative hardware records before changing firmware, pin assignments, memory assumptions or protocol definitions.

## Design history

The original proposal includes dashboard control, sensor telemetry, MQTT topics, InfluxDB persistence and device-state context for the AI. These are planned capabilities, not current implementation claims. Protocol details and hardware decisions must be recorded only after they are verified and approved.
