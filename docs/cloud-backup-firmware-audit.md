# Coco firmware integration and cloud backup audit

Audit date: 2026-12-17  
Branch observed: `feature/smart-home-schema-v1.1`  
Scope: read-only source/configuration inspection and architecture proposal. No firmware was built, uploaded, run against hardware, or connected to a backend. No source, firmware, pin, or production configuration was changed.

## Executive finding

Cloud Backup is **not ready to implement or enable**. Coco currently supports a local model plus a simulation-only command path. There is no cloud fallback client, backend, HTTP API, ESP32-C3 project, Coco-to-ESP transport, or physical dispatcher. The newly present PlatformIO folders are `ESP/` and `STM/` at repository root, not under `projects/`; both are untracked working-tree content and were preserved.

The ESP project targets an ESP32-S3 DevKitC-1, while the stated network role belongs to ESP32-C3. The ESP code uses plaintext MQTT and one-way UART TX; the STM project has no UART command parser. Consequently, the current firmware pair does not implement the proposed ESP32-C3 → backend → STM32 path, and the S3 MQTT-to-STM path is not end-to-end functional in the inspected code.

The Coco output contract remains schema v1.0. It allows robot `drive` and simulated `light`/`fan`/`door` commands, while the requested smart-home hardware contract is v1.1 with a different allowlist. The prior schema change has not been applied. Resolve that contract and its robot compatibility before either AI route can share a production dispatcher.

## 1. Repository and working-tree structure

- Coco Python application: `ai/`, `core/`, `workflow/`, `config/`, `simulation/`, `tests/`.
- Existing transport and architecture notes: `communication/README.md`, `info.md`, `project_context.md`, `docs/architecture-map.md`.
- Firmware actually present: `ESP/` and `STM/`; there is no `projects/` directory in this checkout.
- `ESP/` and `STM/` were untracked before this report. Their content, including existing ignored `.pio` build metadata, was not modified or removed.
- The STM32 project does not contain implementation tests; `STM/test/README` is a PlatformIO placeholder. `ESP/test/README` is likewise a placeholder. No `pio`/`platformio` executable was found on PATH, so no PlatformIO build was attempted.

## 2. Firmware project identity and dependencies

| Project path | PlatformIO environment | Framework | Declared dependencies | Observed scope |
|---|---|---|---|---|
| `ESP/` | `esp32-s3-devkitc-1`; platform `espressif32` | Arduino | `knolleary/PubSubClient` (version not pinned) | Wi-Fi + public MQTT broker; MQTT callback writes simple text to UART TX |
| `STM/` | `bluepill_f103c8`; platform `ststm32` | Arduino | `Adafruit SSD1306 ^2.5.18`, `L298N ^2.0.3` | L298N motor random actions, OLED display, animated eyes |

There is no ESP32-C3 `platformio.ini` in the repository. The configured ESP board is explicitly S3; do not treat it as C3. The STM PlatformIO environment says Blue Pill F103C8, and `motor_controller.h` also comments F103C8T6. `project_context.md` still records an unresolved F103C6T8 versus F103C8T6 discrepancy. The physical STM part number must be checked against the board marking/BOM before flashing.

Dependencies are declared but not locked to a complete PlatformIO platform/toolchain manifest. `lib/` and `include/` README files are placeholders, not private libraries. No source under `ESP/` implements HTTPS, TLS client configuration, REST, backend authentication, or certificate handling.

## 3. Current topology and responsibilities

```text
Coco on Z Flip5
  local router / local LLM
  -> JSON parser -> schema/business validator -> semantic audit
  -> dispatcher -> MockFirmware only
                         (no physical UART/MQTT dispatch)

ESP project (configured ESP32-S3, not C3)
  Wi-Fi -> public MQTT broker (TCP 1883, non-TLS)
  MQTT callback accepts literal true/false
  -> UART1 TX only, GPIO 43, 115200 8N1, "on\n" / "off\n"

STM project (Blue Pill F103C8 PlatformIO target)
  Serial1 115200 -> boot/OLED diagnostics only
  random motor state machine + OLED/eye behavior
  No Serial1 receive/parser/command dispatch found
```

The documented intended smart-home route (Mini-PC ↔ S3 ↔ C3 ↔ STM32B) is only a design note. The checked-in ESP project is configured for S3, while the STM project is a robot controller with L298N and OLED logic. No second STM32B smart-home firmware project was found.

## 4. STM32 random action logic and preservation evidence

Primary motor behavior is in `STM/src/motor_controller.cpp`; pin declarations/API are in `STM/include/motor_controller.h`; startup and periodic calls are in `STM/src/main.cpp`. `motorInit()` begins in `ACT_THINK`; `motorUpdate()` advances a timed state machine and `pickNextAction()` selects a different action from the current one. Existing random ranges include think duration, short forward/backward/turn durations and speeds, and wiggle step count/speed/timing. The OLED/eye implementation in `STM/src/robo_eyes.cpp` independently randomizes gaze, expression, mirroring, blink and timing. `randomSeed(analogRead(PA0) ^ micros())` is in `roboEyesInit()`.

No firmware integration change is authorized by this audit. For a later integration, keep transport in a separate module and do not edit the random selection/state machine. Capture and compare these baseline hashes before/after any firmware patch; these hashes identify the exact untracked sources inspected in this audit:

| File | SHA-256 baseline |
|---|---|
| `STM/src/motor_controller.cpp` | `0e02e637fe78c1f39bfb52f32adc57a6445d265a84d3e7df018f4135a2fd13b3` |
| `STM/include/motor_controller.h` | `753987c10547c6942a202002b6976ee260b686d7701fc722741571631abcdb77` |
| `STM/src/main.cpp` | `50aa78a69b89d3d7357715697a3dc7c959b3a1316fb48146e23c0236e81a84d3` |
| `STM/src/robo_eyes.cpp` | `48ed1e11120aa85b27f33a773e672cfc3099f3ed30c6275e5f5d03ab891372b6` |

Because these firmware directories are untracked, Git cannot provide a prior committed version or meaningful `git diff` baseline for them. Preserve this report/hash record or add the firmware to reviewed version control before future modifications. In addition to hash comparison, review the firmware diff and run deterministic tests for any newly added transport module; do not refactor random behavior as part of that work.

## 5. UART, GPIO, Wi-Fi and protocol evidence

### ESP project

- UART: `Serial1.begin(115200, SERIAL_8N1, -1, 43)` configures no RX pin and TX GPIO 43. It sends newline-terminated ASCII `on` or `off`; no message ID, device ID, schema version, checksum, ACK, timeout, framing parser, or replay protection exists.
- Wi-Fi: SSID/password are compiled as plaintext constants in `ESP/src/main.cpp`. Values are intentionally omitted from this report. Treat the credential as exposed in source history/workspace and rotate it; migrate future provisioning to a protected mechanism. Do not reuse these credentials for cloud authentication.
- MQTT: `broker.hivemq.com:1883`, a fixed topic, PubSubClient callback, no TLS client, no broker authentication, and no application-level authorization are configured. Payload is logged. The callback maps `true`/`false` to UART text.
- Reconnection: Wi-Fi reconnect loops until connected; MQTT reconnect attempts every three seconds. No bounded startup/network timeout or backend request deadline exists.

### STM project

- UART: `Serial1.begin(115200)` and `.println()` are used for startup/OLED diagnostics. No `Serial1.available()`, read, frame parser, ACK, or command handling is present. Exact UART pins are not explicitly assigned in source; resolve them from the selected STM32 Arduino core, board variant, and schematic before wiring.
- Motor GPIO comments: PA0 (ENA/PWM), PA1/PA2 (left direction), PA6 (ENB/PWM), PB0/PB1 (right direction).
- OLED I2C comments/configuration: PB7 SDA and PB6 SCL. LED uses `LED_BUILTIN`/PC13 comment.
- ESP GPIO 43 is a source-level TX assignment for the configured S3 board. No schematic or verified physical connection to the STM UART pins was provided. Do not infer the matching STM RX pin or cross-connect based only on these files.

No sensor, servo, water pump, telemetry parser, HTTPS, Wi-Fi, or MQTT code appears in the STM project.

## 6. Coco workflow and current schema boundary

The current graph is `workflow/graph.py` + `workflow/nodes.py`: input/STT → context → optional fast local rules → local LLM → `core/parser.py` → JSON Schema and Pydantic checks in `core/validator.py` → exact command semantic audit in `ai/commands.py` → `core/dispatcher.py` → `MockFirmware` → response/TTS. `simulation/index.html` submits to the same simulator API/workflow; it does not independently dispatch commands. `LlamaClient` points to the configured local OpenAI-compatible endpoint. There is no cloud fallback branch or cloud provider/backend client.

`Settings` requires `execution_mode="simulation"`; the dispatcher type/call is bound to `MockFirmware`. There is no `dispatch_enabled` setting in the inspected repository. Thus Python physical dispatch is disabled by architecture/configuration, but the requested literal flag is absent and should be introduced only in an implementation task with explicit approval and fail-closed default. Separately, the ESP firmware already contains a real Wi-Fi/MQTT-to-UART side-effect path; it is not controlled by Coco's setting.

The checked-in `config/coco_schema.json` and validator accept schema `1.0`, require `target`, and allow `drive`, `light`, `fan`, and `door`. They do not match the requested smart-home v1.1 device/action contract. Both Local AI and a future Cloud AI must feed the same parser/validator/audit/dispatcher path; provider-specific validation must never authorize dispatch. Do not build cloud transport until the v1.1-versus-robot command compatibility question is resolved.

## 7. Minimum-change firmware integration points

1. Add a separate Coco transport adapter behind the existing dispatcher interface, disabled by default, with one canonical validated command envelope and a simulated adapter retained for tests/UI.
2. Define transport ownership from verified wiring. Current evidence does not support choosing S3 or C3 as the actual network gateway. If C3 is the approved cloud gateway, obtain its project/board and its LAN link to Z Flip5/S3 first.
3. Add a separate ESP network client module only after board identity and security provisioning are settled. For the present S3 project, do not silently rename/reuse it as C3.
4. Add a separate STM UART receive/command module and bounded ACK/state machine. Do not place transport parsing inside the random motor action implementation. First identify whether this robot firmware is intended to receive robot commands at all; its current role is autonomous randomized motor/eyes behavior.
5. Define per-controller commands and device registry. The present STM firmware's motor controls do not implement smart-home servo/pump devices; no STM32B smart-home firmware is present.

## 8. Cloud fallback architecture proposal

```text
Microphone -> Wake gate -> Whisper/STT -> Coco workflow
                                      -> local router/local AI (primary)
                                      -> cloud fallback policy (only on eligible local unavailability)
                                             -> Coco-to-approved ESP network gateway
                                             -> HTTPS Cloud Backend
                                             -> provider adapter (API key held server-side)
                                      <- candidate structured output
JSON parser -> shared v1.1 validator -> semantic audit -> dispatcher
     -> simulation adapter by default; physical ESP/STM transport only after separate approval
     -> response/TTS (existing local Coco path)
```

Cloud output is untrusted candidate data. It must return through Coco's existing `parse_output`, `validate_output`, and `ai.commands.audit` path. A cloud response that is invalid, incomplete, unsupported, or fails audit is rejected; it must not cause a second execution. Fallback should be restricted to explicit local inference unavailability/timeout policy, not semantic-audit rejection or safety-validation failure. Preserve the original request/transcript and use one `request_id` across retries to prevent duplicate actuation. Do not send microphone audio by default; STT remains local and only the minimum transcript/context needed for the task is sent.

Cloudflare Workers is a plausible thin HTTPS API/provider adapter: current official documentation describes server-side secrets and outbound `fetch`, and documents request/CPU/resource limits. Confirm the applicable plan limits and model provider latency/cost before selection; Workers CPU time is bounded and plan-specific, while waiting on outbound network calls is treated separately. Use Worker secrets (not plaintext `vars`) for provider credentials. A conventional managed backend (for example a small container service) is also viable if provider SDK/runtime needs exceed a Worker; select by measured timeout/streaming, region/data residency, operating cost, and observability requirements. No service was provisioned and no provider/account was assumed. [Cloudflare Workers limits](https://developers.cloudflare.com/workers/platform/limits/) · [Workers secrets](https://developers.cloudflare.com/workers/configuration/secrets/) · [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/).

## 9. Proposed provider-neutral API contracts (not implemented)

The request path should be authenticated at both device-to-backend and Coco-to-gateway boundaries. HTTPS is mandatory for the gateway-to-backend leg; the local leg also needs authenticated peers and replay protection. No credentials, provider keys, endpoint, device identity, or TLS trust root currently exists in the repository.

### `POST /v1/ai/fallback`

Suggested request envelope:

```json
{
  "request_id": "UUID",
  "device_id": "provisioned-device-id",
  "schema_version": "1.1",
  "user_input": {"text": "Mở cửa"},
  "context": {"locale": "vi-VN", "mode": "simulation"},
  "deadline_at": "2026-12-17T00:00:00Z"
}
```

`deadline_at` is illustrative; define clock-skew handling and maximum duration during implementation. Whitelist context fields and omit memory/history, secrets, audio, and sensor values unless specifically required and approved. Enforce a small configured body-size cap, authentication, per-device rate limits, request ID deduplication, and a hard end-to-end timeout at each hop.

Suggested success response:

```json
{
  "request_id": "same-UUID",
  "status": "ok",
  "provider": {"name": "provider-neutral", "model": "model-id"},
  "structured_output": {
    "schema_version": "1.1",
    "intent": "smart_home_control",
    "commands": [{"device": "door_servo", "action": "open", "parameters": {}}],
    "response": "Mình sẽ mở cửa trong mô phỏng."
  }
}
```

`structured_output` is still only an untrusted proposal; it does not contain an ACK and cannot be sent to firmware directly. Error responses should have a stable `status`/`error_code` (`unauthorized`, `rate_limited`, `deadline_exceeded`, `provider_unavailable`, `invalid_request`, `upstream_error`) and the same request ID where known. Do not include provider raw traces, secrets, or prompt dumps. `GET /v1/health` should return service readiness/version only, require rate limiting, and reveal no configuration or secret state.

If ESP32-C3 proxies the API, the Coco↔C3 local contract needs its own authentication, bounded payload, deadline, response correlation and error codes. The precise transport (direct HTTPS from Z Flip5 to C3 versus a verified S3/C3 local hop) cannot be specified until hardware topology and firmware are provided.

## 10. Security, compatibility and safety risks

- **Credential exposure:** ESP source contains plaintext Wi-Fi credentials. Rotate the exposed credential and remove it from future source revisions/history through an approved secret-handling process. This report does not reproduce the value. No provider API key was found in the inspected firmware.
- **Unauthenticated control path:** ESP subscribes to a public, non-TLS MQTT broker/topic and accepts `true`/`false`; this is unsuitable for actuator control. Do not use this path for production/cloud commands.
- **UART mismatch:** S3 sends TX-only newline text; STM has no receive parser or ACK. No end-to-end command or safety guarantee exists.
- **Board mismatch:** requested C3 role vs configured S3 project, and unresolved STM MCU identity. Pin selection cannot be finalized.
- **Schema mismatch:** Coco v1.0, current simulated devices, requested smart-home v1.1, robot `drive` compatibility and actual firmware capabilities are not aligned.
- **Safety configuration absent:** no telemetry freshness/trust policy, pump water-level interlock, pump run-time cutoff, servo angle bounds, actuator state confirmation, watchdog, or safety firmware behavior was found. Do not enable pump/servo dispatch until defined and enforced in firmware independently of AI.
- **Retry/replay risk:** current firmware protocol has no correlation/idempotency/ACK; a cloud timeout could otherwise produce ambiguous duplicate commands.
- **Privacy/availability/cost:** cloud sends user data off-device and adds network/provider failure and billing modes. Define consent/data minimization, retention, rate budgets and user-facing fallback behavior.
- **Logging:** ESP currently logs received MQTT payloads. Future logs must redact credentials/tokens and avoid full user transcripts or sensitive context by default.
- **Literal `dispatch_enabled=false`:** no such config exists. Python's simulation-only mode blocks physical dispatch, but the requirement cannot be verified as a named flag.

## 11. Staged implementation plan

1. **Hardware inventory and safety sign-off:** confirm physical S3/C3 boards, STM part number, schematics, voltage levels, UART pins, smart-home STM32B firmware, sensors/actuators and failsafe requirements. Rotate exposed Wi-Fi credentials.
2. **Contract freeze:** approve schema v1.1 including robot `drive` compatibility, command/device registry, telemetry envelope, servo bounds, pump interlock and firmware-enforced run-time cap. Add protocol compatibility/versioning and error/ACK definitions.
3. **Offline protocol design/tests:** specify length/encoding, framing, checksum/authentication, IDs, deadlines, duplicate suppression, ACK semantics, device state, fail-safe boot/disconnect behavior. Add host-side tests/fuzz cases and retain exact random logic hashes.
4. **Local Coco routing only:** keep local AI primary; introduce a provider interface and explicit cloud-eligible failure policy, but keep network fallback and dispatch disabled. Run shared parser/validator/audit tests against Local and fake Cloud responses.
5. **Backend prototype, no actuator access:** implement provider-neutral API in a non-production environment after approval; secrets server-side; test auth, limits, timeouts, malformed provider output, rate limiting, redaction and error mapping.
6. **Gateway firmware on identified board:** implement HTTPS client with certificate validation, bounded payload/deadline and device authentication. Do not add provider credentials. Keep S3/C3 roles distinct and verify the local Coco-to-gateway path.
7. **STM command adapter separate from random loop:** only after command ownership and safety policy are settled, add an isolated parser/ACK module and prove random-action source hashes/diffs unchanged. Test on bench with motors disconnected or safe fixtures first.
8. **Simulation and staged hardware validation:** keep `dispatch_enabled=false` until reviewed bench tests and explicit enablement approval. First use mock/fake gateway, then hardware-in-loop with actuators physically isolated; add watchdog/interlock tests before any controlled actuator trial.

## 12. Expected files for a future implementation

These are planning candidates only; no such edits were made in this audit.

| Area | Likely files |
|---|---|
| Coco cloud client/fallback policy | new `ai/cloud_fallback.py` or provider adapter; `ai/llama_client.py`; `config/settings.py`; `workflow/nodes.py`; `workflow/graph.py` |
| Shared contract and validation | `config/coco_schema.json`; `core/validator.py`; `core/parser.py`; `ai/commands.py`; `tests/test_safety.py`; `tests/test_voice_and_audit.py`; new cloud fallback tests |
| Dispatcher/transport gate | `core/dispatcher.py`; new `core/transports/` interface; configuration for explicit fail-closed `dispatch_enabled`; tests asserting no physical send by default |
| ESP gateway | identified ESP project `platformio.ini`; separate `src/` modules for HTTP/TLS, provisioning, command envelope and response correlation; host/unit tests where feasible |
| STM protocol adapter | `STM/platformio.ini`; new transport source/header and tests only; avoid edits to `motor_controller.cpp` random algorithm |
| Documentation | `communication/README.md`, `docs/architecture-map.md`, `project_context.md`, API/protocol specification, deployment/security notes |

## Conclusion

The architecture direction is viable, but the current repository and firmware are **not ready for Cloud Backup deployment or hardware command integration**. Required inputs are: the actual ESP32-C3 project/board and connection path; confirmation whether the current S3 is retained; verified STM32 part number and schematic/UART pins; STM32B smart-home firmware and device registry; approved schema v1.1 with robot compatibility; servo and pump safety limits/interlocks; protocol/ACK design; rotated Wi-Fi credentials and secure provisioning; backend/provider/account and data-retention policy; and an explicit `dispatch_enabled` gate with review/enablement procedure. Until these exist, keep AI output on the Coco validation/audit path and execution in simulation only.
