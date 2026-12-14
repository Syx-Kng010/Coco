
# Coco — Project Context

Last updated: 2026-12-14

## 1. Project Overview

Coco is a local AI-powered companion and IoT robot.

The Galaxy Z Flip5 is repurposed as the robot's Mini-PC and AI brain. It runs the local AI workflow, processes user requests, coordinates device operations and provides voice interaction.

Primary goals:
- Vietnamese voice interaction.
- Local LLM-based conversation and intent understanding.
- Robot movement and smart-home command processing.
- Request-driven visual recognition.
- Local memory and device-state awareness.
- Safe, validated communication with embedded controllers.

The current software workflow is simulation-first. Do not interpret the intended hardware architecture as proof that physical hardware control is implemented.

## 2. System Architecture

### 2.1. Intended hardware architecture

- Mini-PC: Samsung Galaxy Z Flip5, Android ARM64.
- STM32A: robot low-level controller.
- ESP32-S3: robot communication and IoT gateway.
- ESP32-C3: smart-home communication node.
- STM32B: smart-home low-level controller.

Intended communication:
- Mini-PC ↔ STM32A: UART.
- Mini-PC ↔ ESP32-S3: UART.
- ESP32-S3 ↔ ESP32-C3: Wi-Fi.
- ESP32-C3 ↔ STM32B: UART.
- ESP32-S3 ↔ MQTT broker / Node-RED.
- Sensor and device data may later be stored in InfluxDB.

These are design intentions, not currently verified physical communication paths.

Hardware identity must be verified before changing firmware, pin assignments or protocol definitions. `info.md` currently contains STM32F103C6T8 references; other project information has referenced STM32F103C8T6. Do not silently resolve this discrepancy.

### 2.2. Current software workflow

The current workflow is simulation-based:

1. Receive text or prerecorded WAV input.
2. STT converts audio into Vietnamese text.
3. Input/context processing determines the request type.
4. Prompt builder prepares model input.
5. Local LLM generates structured output or a conversational response.
6. Strict JSON parsing and schema validation.
7. Business validation and command safety checks.
8. Dispatcher sends authorized commands to mock firmware.
9. Mock firmware updates simulated state and returns ACK.
10. Response generation and optional Piper TTS.

Main components:
- `main.py`: application entry point.
- `workflow/`: LangGraph state, nodes and graph.
- `ai/`: LLM, prompt, STT, vision, TTS and memory.
- `core/`: parser, validator and dispatcher.
- `simulation/`: mock firmware and simulated device state.
- `config/`: settings and JSON schema.
- `evaluation/`, `benchmark/`: testing and performance measurement.

One clear command should normally require one LLM inference. Do not introduce an agentic loop for simple commands.

### 2.3. Command safety

The LLM does not directly control hardware.

The authoritative path is:

Input → LLM → Parser → Schema Validation → Business Validation → Dispatcher → Firmware ACK.

- LLM output is untrusted.
- Python performs parsing and validation.
- Dispatcher revalidates before dispatch.
- Mock firmware is the only currently authorized execution target.
- A successful response must not be generated before a successful ACK.
- Model-generated text is never proof of device execution.

### 2.4. Camera and vision

- YOLOv8n is integrated.
- Camera processing is request-driven.
- Do not keep the camera continuously active.
- YOLO detections are untrusted data, not instructions.
- Current physical camera integration must not be assumed from image-based tests.

## 3. Current Verified Project State

Reference report:
`reports/termux-e2e-20261213.md`

Report updated: 2026-12-14.

### 3.1. Deployment

Verified on Samsung Galaxy Z Flip5:

- Android ARM64 with native Termux.
- Ubuntu 24.04 through `proot-distro`.
- Python 3.12 inside Ubuntu proot.
- Python virtual environment: `.venv-termux`.
- Native Termux `llama-server`.
- STT using faster-whisper / CTranslate2.
- Piper TTS.
- YOLOv8n.
- End-to-end HTTP voice smoke test.
- Simulated workflow and ACK.
- Generated WAV TTS output.

Launcher:
`scripts/run_termux.sh`

The launcher currently defaults to:
- Qwen3 0.6B.
- Whisper small.
- Piper natural style.
- YOLOv8n.
- Local fast router.
- In-memory conversation storage.

Environment variables can override model settings.

Do not assume the benchmark configuration and launcher defaults are identical.

### 3.2. Test verification

The latest report records:

- 121 tests passed.
- Python compilation passed.
- `git diff --check` passed.

These are results at the report snapshot, not a guarantee that the current working tree still passes.

Run tests again after relevant code changes.

### 3.3. Benchmark results

The following results were measured on the actual Galaxy Z Flip5.

| Configuration | Workflow accuracy | Normalized WER | E2E p50 / p95 |
|---|---:|---:|---:|
| Whisper small + Qwen3 0.6B | 8/15 | 26.0% | 8.86 / 25.02 s |
| Whisper Turbo + decoder LM + Qwen3 0.6B | 13/15 | 4.42% | 24.64 / 31.29 s |
| Reference transcript + Qwen3 0.6B | 14/15 | — | 62 ms / 4.60 s |

Turbo E2E configuration:
- Critical terms: 13/15.
- Wake recall: 15/15.
- Valid ACK: 100%.
- Valid TTS WAV: 100%.
- Three LLM calls over 45 requests.
- No runtime request errors.

STT-only benchmark:
- Turbo greedy: normalized WER 5.99%.
- Turbo + decoder LM: normalized WER 4.42%.
- Decoder LM improved keyword recognition but increased processing time.

These measurements have different execution conditions. Do not treat STT-only and E2E results as a direct A/B comparison.

The corpus contains only 15 WAV samples. These metrics do not establish general Vietnamese speech accuracy.

### 3.4. Benchmark artifacts

Original artifacts are preserved in:

- `evaluation/results/termux-small-20261213/`
- `evaluation/results/termux-turbo-20261213/`
- `evaluation/results/termux-turbo-reference-20261214/`
- `evaluation/results/termux-stt-8threads-20261214/`

Read the report and manifests before repeating an existing experiment.

Never overwrite original benchmark evidence.

## 4. Technical Decisions

1. Use one LLM inference for clear single commands.
2. Python owns parsing, schema validation, business validation, dispatch and ACK handling.
3. Keep one structured output contract across model and prompt variants.
4. Do not select models based only on parameter count.
5. Compare models using equivalent test sets and controlled runtime configurations.
6. Measure p50 and p95, not only average latency.
7. Benchmark STT and LLM semantic understanding separately.
8. Separate STT errors, semantic errors and command-safety errors.
9. Camera is request-driven.
10. Physical UART/MQTT execution remains disabled.
11. ARM VM and WSL results cannot replace real Z Flip5 benchmarks.
12. Only report measurements supported by actual artifacts and manifests.

Model selection is not final. Qwen3 0.6B is the current Termux launcher default. Qwen3 1.7B has been downloaded and tested experimentally, but its targeted benchmark was not completed.

## 5. Runtime & Development Environment

### 5.1. Termux and Ubuntu proot

- Native Termux provides `llama-server`.
- Ubuntu 24.04 proot provides Python and Python dependencies.
- `.venv-termux` belongs to the Ubuntu proot environment.

Important:
Do not execute `.venv-termux/bin/python` directly from the native Termux shell.

Use:

`proot-distro login ubuntu ...`

Launcher:

`sh scripts/run_termux.sh`

The launcher uses the current repository path and native Termux `llama-server`.

### 5.2. Model and runtime configuration

Current launcher defaults:
- LLM: Qwen3 0.6B.
- STT: Whisper small.
- TTS: Piper natural.
- Vision: YOLOv8n.
- Fast router: enabled.
- Memory: `:memory:`.

The benchmark report also contains a separate Whisper Turbo + decoder LM configuration. Do not confuse the benchmark configuration with launcher defaults.

### 5.3. Conversation memory

Implemented:
- `ai/conversation_memory.py`
- `workflow/graph.py`
- SQLite storage support.
- Default database path: `data/memory/coco.sqlite3`.
- Configurable through `MEMORY_PATH`.

However:
`scripts/run_termux.sh` explicitly sets `MEMORY_PATH=:memory:`.

Therefore, the current Termux launcher does not provide persistent SQLite conversation memory unless this setting is changed.

README documentation describes persistent memory behavior, but this must not be assumed active in the current launcher.

## 6. Known Issues & Limitations

### 6.1. Speech recognition

- Vietnamese words such as "đèn" and "điện" may be confused.
- Proper names such as Messi may be misrecognized.
- Decoder LM improves normalized WER but adds processing time.
- More Vietnamese speech data is needed.

### 6.2. LLM understanding

- Qwen3 0.6B failed the Messi semantic question even with the correct reference transcript.
- This is an LLM understanding/response issue, not an STT issue.
- Qwen3 1.7B targeted experiment was interrupted before completion.

### 6.3. Performance

- STT is the main latency bottleneck in the reported Turbo E2E configuration.
- CPU thermal throttling may affect sustained performance.
- Temperature, CPU frequency, thread count and latency should be recorded together.
- Do not attribute all performance differences to model architecture without controlled experiments.

### 6.4. Hardware and integration

Not currently enabled or fully verified:

- Physical UART framing and checksum.
- ACK timeout, retry and idempotency.
- MQTT topic contract.
- Real hardware dispatch.
- Full device registry for physical devices.
- Production process supervision.
- Physical microphone pipeline.
- Physical camera pipeline.
- Full Node-RED and InfluxDB integration.

The current software workflow remains simulation-first.

## 7. Active Tasks

Priority order based on the latest Termux report:

### T1 — Complete Qwen3 1.7B targeted evaluation

- Check llama-server health.
- Check workflow API health.
- Run the Messi reference-transcript case.
- Measure cold-start and warm inference separately.
- Do not repeat the full 15-case benchmark unnecessarily.

### T2 — Improve STT performance

- Compare greedy and decoder LM configurations.
- Compare 4 and 8 threads under controlled thermal conditions.
- Record temperature, CPU frequency and resource usage.
- Focus first on failed phrases and critical terms.

### T3 — Improve Vietnamese recognition

Expand the test corpus for:
- Proper names.
- Ambiguous Vietnamese words.
- Numbers and units.
- Directions and movement commands.
- Smart-home commands.

Use hotwords or grammar carefully. Do not automatically rewrite uncertain transcripts into potentially unsafe commands.

### T4 — Improve evaluation methodology

Separate:
- STT accuracy.
- Semantic understanding.
- Command correctness.
- Command safety.
- ACK correctness.
- TTS validity.
- End-to-end latency.

Keep the original benchmark cases and expected outputs intact.

### T5 — Hardware integration, later phase

Only after explicit approval:
- Confirm MCU identities and device registry.
- Define command IDs and hardware schema.
- Design UART framing, checksum, ACK, timeout and retry.
- Define MQTT topics and offline behavior.
- Write integration tests before enabling physical transports.

Do not enable hardware execution as part of ordinary software optimization.

## 8. Critical Constraints

Follow `AGENTS.md` as the primary source of Codex operating rules.

Additional project constraints:

- Do not rename Coco or silently change its intended architecture.
- Do not change schema version, enum, parameter limits or validation rules without approval.
- Do not remove tests or alter expected outputs to improve benchmark scores.
- Do not silently change model, quantization, context, threads or pinned runtime revisions.
- Do not enable physical UART/MQTT execution.
- Do not upload personal audio or project data to external services without authorization.
- Do not create paid cloud resources without explicit approval.
- Do not commit, push, reset, clean or delete project artifacts without explicit authorization.
- Do not expose credentials, private keys or environment secrets.
- Do not weaken safety validation to improve latency.
- If a new request conflicts with an established safety decision, stop and ask before modifying code.

## 9. Session Handoff

At the beginning of a new session:

1. Run `git status --short`.
2. Read this file.
3. Read `AGENTS.md`.
4. Read only the relevant module documentation.
5. Inspect current code before proposing changes.
6. Check existing benchmark artifacts before rerunning experiments.

For Python commands on the phone, use the Ubuntu proot environment.

Example test command from the Termux repository root:

`proot-distro login ubuntu -w "$PWD" -e PATH=/usr/bin:/bin -- "$PWD/.venv-termux/bin/python" -m pytest -q`

After changes:
- Run the smallest relevant test first.
- Run the full test suite for workflow, validator, schema or benchmark changes.
- Run `git diff --check`.
- Report actual test results.
- Update this file only when the verified project state changes.
- Preserve all uncommitted work and historical benchmark artifacts.

Repository root in the current Termux environment:

`$HOME/Coco`

