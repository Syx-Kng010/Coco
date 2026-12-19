# Coco Architecture Map

Source navigation for the current Python application. Source code is the authority; this page distinguishes working simulation paths from intended hardware design. It is not a wiring or firmware specification.

## 1. System Overview

- **IMPLEMENTED:** Python application accepts text or audio, builds request context, uses local rules and/or a local LLM, validates structured output, runs deterministic semantic checks, and updates a stateful mock. Optional TTS and bounded SQLite/in-memory conversation memory are available.
- **PARTIAL:** Browser camera frames are processed through a local YOLO adapter when the camera session is active. CLI can read normalized detection JSON, subject to the active observation condition in [Runtime Execution Flows](#4-runtime-execution-flows).
- **PLANNED / NOT IMPLEMENTED:** Physical controller communication, UART/MQTT dispatch, and physical ACK handling. The controller paths shown by the mock are labels only. See [Hardware and Simulation Boundaries](#10-hardware-and-simulation-boundaries).

The application safety path is Python-owned: model output is untrusted and must pass parsing, structural/business validation and semantic command audit before reaching the simulation dispatcher. The dispatcher currently talks only to `MockFirmware`.

## 2. Repository Structure

| Path | Role |
|---|---|
| [`ai/`](../ai/) | LLM client, prompt/router, commands/audit, STT/rescoring, TTS, memory, voice gate, camera and vision adapters |
| [`core/`](../core/) | JSON parser, schema/business validator and dispatcher |
| [`workflow/`](../workflow/) | LangGraph construction, node functions and `CocoState` |
| [`simulation/`](../simulation/) | `MockFirmware`, HTTP server, browser UI and idle sound asset |
| [`config/`](../config/) | `Settings`, Coco schema, prompt templates and STT decoder configuration |
| [`scripts/`](../scripts/) | Application launchers, runtime setup and evaluation utilities |
| [`benchmark/`](../benchmark/), [`evaluation/`](../evaluation/) | Measurement harnesses, metrics and fixed cases |
| [`tests/`](../tests/) | Unit, integration and HTTP/workflow behavior tests |
| [`deploy/`](../deploy/) | Pinned model/runtime metadata and deployment configuration |
| [`voice/`](../voice/), [`voice_new/`](../voice_new/) | Audio samples and transcript material, not Python application modules |

## 3. Entry Points and Startup Sequence

- **CLI request:** [`main.py`](../main.py), `main()`: parse `--text` or `--audio`, load `Settings.from_env()`, create `LlamaClient` and `ConversationMemory`, build graph, invoke it, print final Coco JSON. `--detections`, `--tts`, `--play` and `--report` are optional. The CLI closes client and memory in `finally`.
- **Web service (normal launcher):** [`scripts/run_simulation.py`](../scripts/run_simulation.py), `main()`: load settings, verify pinned model artifact size/hash, check local ports, start llama service, optionally initialize Faster Whisper or start Whisper.cpp server, create `Simulator`, bind HTTP on loopback port 7860 and the browser realtime WebSocket on loopback port 7861. Browser API traffic (text/audio input, status, settings, memory, job updates, camera frames/status, and TTS audio) uses the persistent WebSocket; HTTP serves the page/static assets and retains API routes for compatibility. Cleanup closes both servers, simulator and child processes.
- **Web service (direct):** [`simulation/web.py`](../simulation/web.py), `main()`: create `Simulator(Settings.from_env())` and HTTP server; skips the model-pin and service startup sequence performed by `scripts/run_simulation.py`.
- **Termux:** [`scripts/run_termux.sh`](../scripts/run_termux.sh) enters Ubuntu via `proot-distro` and invokes the simulation runner. It does not enable hardware transport.

`Settings` enforces `execution_mode="simulation"` and limits retries to 0 or 1 ([`config/settings.py`](../config/settings.py)).

## 4. Runtime Execution Flows

### 4.1 Main request lifecycle

```mermaid
flowchart TD
    A[CLI or Web input] --> B[input_node: text or STT]
    B -->|error| R[response_node]
    B --> C[context_node: mock state, memory, camera]
    C -->|error| R
    C --> D[router_node]
    D -->|local proposal or camera control| V[validator_node]
    D -->|no proposal| L[llm_node: CocoRouter selects Local or configured Cloud]
    L -->|error| R
    L --> V
    V -->|invalid and retry budget remains| L
    V -->|valid| S[audit_node]
    V -->|invalid and no retry| R
    S -->|audit error or vision request| R
    S -->|commands| X[dispatch_node]
    S -->|no commands| R
    X --> R
    R --> T[tts_node, optional]
    T --> M[memory_node]
```

Graph edges and retry routing are in [`workflow/graph.py`](../workflow/graph.py), `build_graph()`. Node transformations are in [`workflow/nodes.py`](../workflow/nodes.py), `make_nodes()`. Validation failures alone are recoverable; LLM, context, semantic audit and dispatch errors go to response.

### 4.2 LLM and validation pipeline

```mermaid
flowchart TD
    A[transcript and context] --> B[CocoRouter snapshots backend]
    B -->|Local| C[LlamaClient and local OpenAI-compatible endpoint]
    B -->|Cloud| D[Configured Coco Worker HTTPS fallback]
    C --> E[candidate JSON]
    D --> E
    E --> F{complete response and content?}
    F -->|no| X[InferenceError or client exception]
    F -->|yes| G[parse_output]
    G --> H[JSON Schema validation]
    H --> I[Pydantic business validation]
    I --> J[ai.commands.audit]
    J -->|mismatch| Y[reject before dispatch]
    J -->|pass| Z[eligible for dispatch if commands exist]
```

`router_node()` snapshots the selected inference backend for the request. Local `LlamaClient` still constructs its configured prompt; Cloud `CloudBackendClient` sends the bounded request and context to the Worker, which constructs its provider prompt. Both return candidate JSON to the same parser and safety path. Cloud selection is disabled when the server lacks the real HTTPS Worker URL, device ID or matching token. No Worker endpoint is provisioned by this change. See [`workflow/nodes.py`](../workflow/nodes.py), [`ai/router.py`](../ai/router.py), [`ai/llama_client.py`](../ai/llama_client.py), and [`ai/cloud_client.py`](../ai/cloud_client.py).

### 4.3 Command dispatch

```mermaid
flowchart TD
    A[validated output] --> B[dispatcher revalidates whole output]
    B --> C{all commands supported?}
    C -->|no| X[reject whole batch]
    C -->|yes| D[execute sequentially]
    D --> E[MockFirmware result: status, simulated, route, command]
    E --> F{success?}
    F -->|yes| G[update in-memory simulated state]
    F -->|no| H[leave state; stop remaining batch]
    G --> I[workflow response uses execution results]
    H --> I
```

See [`core/dispatcher.py`](../core/dispatcher.py), `dispatch()`, and [`simulation/mock_firmware.py`](../simulation/mock_firmware.py), `MockFirmware.supports()` / `execute()`.

### 4.4 Audio processing

```mermaid
flowchart TD
    subgraph CLI
      A[--audio WAV] --> B[input_node calls transcribe]
      B --> C[workflow]
      C --> D[optional --tts WAV]
      D --> E[optional --play via ffplay]
    end
    subgraph Web
      F[WebSocket binary audio upload] --> G[listen: validate or ffmpeg normalize]
      G --> H[transcribe]
      H --> I[VoiceGate.accept]
      I -->|accepted| J[submit async job to workflow]
      I -->|wake-only or rejected| K[return decision; wake-only speaks prompt]
      J --> L[workflow TTS WAV and audio URL]
    end
```

`transcribe()` checks WAV format and chooses Faster Whisper when `stt_backend="faster_whisper"`; otherwise it uses configured `whisper_url` if set, else the Whisper.cpp binary. There is no backend fallback after a selected path fails. CLI does not use `VoiceGate`; Web `/api/voice` does. TTS chooses eSpeak or Piper from settings; `tts_node` catches synthesis errors after final response construction, records `state.error`, and still allows memory node to run. See [`ai/whisper_engine.py`](../ai/whisper_engine.py), [`ai/voice_gate.py`](../ai/voice_gate.py), [`ai/tts_engine.py`](../ai/tts_engine.py), [`simulation/web.py`](../simulation/web.py).

### 4.5 Camera and vision processing

```mermaid
flowchart TD
    A[Browser JPEG] --> B[POST /api/frame with generation]
    B --> C[Simulator.frame active/generation check]
    C --> D[YoloDetector.detect]
    D --> E[detection list]
    E --> F[CameraSession.accept and snapshot]
    F --> G[vision request enters workflow context]
    G --> H[response uses detection labels; no actuator dispatch]
    I[CLI --detections JSON] --> J[load_detections on explicit vision request]
    J --> G
```

Web detector output items are `{label, confidence, bbox}`; bbox is four normalized coordinates. CLI file format is exactly `{"detections": [...]}`; each item requires label (1–80 chars), confidence 0–1 and four-number bbox, with at most 32 items and confidence below 0.5 filtered. `context_node()` reads this path only for an explicit vision request **and only when the selected camera observation is active**. CLI does not activate a camera session itself, so `--detections` alone may not be consumed. See [`ai/yolo_engine.py`](../ai/yolo_engine.py), [`ai/vision.py`](../ai/vision.py), [`ai/camera.py`](../ai/camera.py), `Simulator.frame()` in [`simulation/web.py`](../simulation/web.py), and `context_node()` in [`workflow/nodes.py`](../workflow/nodes.py).

### 4.6 Error handling and lifecycle

```mermaid
flowchart TD
    A[request] --> B{input/context valid?}
    B -->|no| R[safe response]
    B -->|yes| C[workflow]
    C --> D{validation error?}
    D -->|retry budget remains| C
    D -->|otherwise| R
    C -->|LLM/audit/dispatch error| R
    R --> T[optional TTS; error recorded]
    T --> M[memory update]
    W[Web request] --> J{voice lock or two-job limit}
    J -->|busy| X[reject request]
    J -->|available| Q[daemon job thread]
    Q --> C
    K[camera timer expiry] --> S[stop session and emit event]
    S --> P[separate timeout speech thread]
    Z[shutdown] --> CL[close camera, client, memory, child services]
```

Web uses a threaded HTTP server plus a loopback WebSocket server, serializes most `chat()` graph calls with a simulator lock, allows camera control outside that lock, limits STT to one active call and admits at most two running jobs. Job records are capped/trimmed as completed jobs accumulate. The WebSocket accepts browser origins only from the local UI and limits frames to 2 MB. `CameraSession` expires after 30 seconds by default; workflow freezes evidence and closes the session for vision inference. See [`simulation/web.py`](../simulation/web.py), [`simulation/realtime.py`](../simulation/realtime.py), [`ai/camera.py`](../ai/camera.py), [`workflow/graph.py`](../workflow/graph.py).

## 5. Core Modules and Responsibilities

| Area | Key files and symbols | Responsibility |
|---|---|---|
| Orchestration | [`workflow/graph.py`](../workflow/graph.py) `build_graph`; [`workflow/nodes.py`](../workflow/nodes.py) `make_nodes`; [`workflow/state.py`](../workflow/state.py) `CocoState` | Build graph, implement node transformations and carry partial state |
| Configuration | [`config/settings.py`](../config/settings.py) `Settings` | Read environment, validate backend choices and enforce simulation-only mode |
| Router and prompt | [`ai/local_router.py`](../ai/local_router.py) `resolve_local`; [`ai/router.py`](../ai/router.py) `CocoRouter`; [`ai/prompt_builder.py`](../ai/prompt_builder.py) `runtime_messages`; [`ai/llama_client.py`](../ai/llama_client.py); [`ai/cloud_client.py`](../ai/cloud_client.py) | Deterministic fast routes and inference-only Local/Cloud selection; both candidates enter the same workflow parser and safety pipeline |
| Output contract | [`core/parser.py`](../core/parser.py) `parse_output`; [`core/validator.py`](../core/validator.py) `Command`, `CocoOutput`, `validate_output`; [`config/coco_schema.json`](../config/coco_schema.json) | Strict JSON parsing and structural/business rules |
| Sensor telemetry | [`core/telemetry.py`](../core/telemetry.py) `validate_sensor_telemetry`; [`config/sensor_telemetry_schema.json`](../config/sensor_telemetry_schema.json) | Independent sensor-only envelope with explicit unavailable/error states |
| Semantic command check | [`ai/commands.py`](../ai/commands.py) `parse_commands`, `audit` | Compare actuator proposal with conservative grammar on original transcript |
| Dispatch/simulation | [`core/dispatcher.py`](../core/dispatcher.py) `dispatch`; [`simulation/mock_firmware.py`](../simulation/mock_firmware.py) `MockFirmware` | Revalidate, preflight simulated registry, update mock state and return simulated result |
| Audio | [`ai/whisper_engine.py`](../ai/whisper_engine.py) `transcribe`; [`ai/stt_decoder.py`](../ai/stt_decoder.py); [`ai/voice_gate.py`](../ai/voice_gate.py) `VoiceGate`; [`ai/tts_engine.py`](../ai/tts_engine.py) `synthesize` | STT backends/rescoring, Web wake gate and optional speech output |
| Vision | [`ai/camera.py`](../ai/camera.py) `CameraSession`; [`ai/yolo_engine.py`](../ai/yolo_engine.py) `YoloDetector`; [`ai/vision.py`](../ai/vision.py) `Detection`, `load_detections` | Time-limited observation state, JPEG inference and CLI JSON validation |
| Memory | [`ai/conversation_memory.py`](../ai/conversation_memory.py) `ConversationMemory` | SQLite or in-memory bounded facts/turns; stored commands do not authorize replay |
| Web simulator | [`simulation/web.py`](../simulation/web.py) `Simulator`, `make_server` | Local API/UI, jobs, voice/camera ingress and shared simulated workflow |

## 6. Data Contracts and Transformation Boundaries

| Boundary | Contract / transformation | Source |
|---|---|---|
| Entry → graph | Partial `CocoState`: transcript/audio path/detection path/TTS destination and Web-only metadata | [`workflow/state.py`](../workflow/state.py), `main.py`, `simulation/web.py` |
| STT → graph | Transcript `str`; WAV must be mono 16 kHz PCM16, ≤30 seconds | [`ai/whisper_engine.py`](../ai/whisper_engine.py) |
| Context → prompt | Dict containing simulation mode/state/time/weather/memory, explicit safety configuration, optional camera/detections | [`workflow/nodes.py`](../workflow/nodes.py) |
| Inference selection → candidate | `CocoRouter` selects Local LlamaClient or configured Cloud Worker; returns candidate content to the same parser | [`ai/router.py`](../ai/router.py), [`ai/llama_client.py`](../ai/llama_client.py), [`ai/cloud_client.py`](../ai/cloud_client.py) |
| LLM → parser | JSON text string → Python dict; duplicate keys/non-finite values/non-object roots rejected | [`core/parser.py`](../core/parser.py) |
| Parser → validator | v1.1 dict → `CocoOutput` containing typed three-field `Command` entries | [`core/validator.py`](../core/validator.py), [`config/coco_schema.json`](../config/coco_schema.json), [schema notes](output-schema-v1.1.md) |
| Validated output → audit | Transcript plus output dict → `{passed, reason}`; exact actuator proposal comparison | [`ai/commands.py`](../ai/commands.py) |
| Sensor ingress → telemetry validator | Separate typed sensor readings with `status`; non-ok values remain null | [`core/telemetry.py`](../core/telemetry.py), [`config/sensor_telemetry_schema.json`](../config/sensor_telemetry_schema.json) |
| Dispatcher → mock | `CocoOutput` → list of `{status, simulated, route, command}` results | [`core/dispatcher.py`](../core/dispatcher.py), [`simulation/mock_firmware.py`](../simulation/mock_firmware.py) |
| JPEG → vision | JPEG bytes → list of `{label, confidence, bbox}`; bbox normalized | [`ai/yolo_engine.py`](../ai/yolo_engine.py) |
| CLI detection file → vision | Exact top-level `{"detections": [...]}` → validated list; size ≤64 KB, at most 32 items | [`ai/vision.py`](../ai/vision.py) |
| Workflow response → TTS | `final_response` text → WAV path, optional | [`workflow/nodes.py`](../workflow/nodes.py), [`ai/tts_engine.py`](../ai/tts_engine.py) |
| Workflow → memory | Transcript/final output/results → stored turn/outcome; max 200 retained turns by default | [`ai/conversation_memory.py`](../ai/conversation_memory.py) |

## 7. Validation and Safety Boundaries

1. **Input:** text length and WAV shape/duration checks. Web HTTP body limits are 8 MB generally and 2 MB for frames.
2. **Model completion:** `LlamaClient.generate()` rejects incomplete or multiple choices, reasoning fields and empty content. OpenAI client retries are disabled.
3. **JSON parsing:** `parse_output()` rejects duplicate keys, NaN/Infinity, malformed/trailing text and non-object roots.
4. **Structural and business validation:** Draft 2020-12 JSON Schema then Pydantic validates v1.1 fields, intent/device/action compatibility, movement parameter names/ranges, configured servo bounds and response constraints. Water-pump start is rejected if safety confirmation or a runtime limit is missing.
5. **Semantic audit:** actuator commands must match the deterministic grammar parse of the request, including intent/order/parameters. Failed audit is not retried.
6. **Dispatch:** revalidate the complete output and check the complete actuator batch before the first simulated execution. Execution then proceeds sequentially and stops on first non-success status. Only MockFirmware is available.
7. **Vision:** vision requests cannot dispatch actuator commands; camera evidence is frozen/closed before inference.

Only structural validation errors are marked recoverable. `Settings.retries` permits 0 or 1 retry; LLM/timeouts, context errors, semantic audit failures and dispatch errors are not replayed. See [`workflow/graph.py`](../workflow/graph.py), [`workflow/nodes.py`](../workflow/nodes.py), [`core/validator.py`](../core/validator.py), [`ai/commands.py`](../ai/commands.py).

## 8. External Dependencies and Services

- **LLM:** OpenAI Python client against configured local OpenAI-compatible API; normal launcher starts llama service through [`scripts/serve_llm.py`](../scripts/serve_llm.py).
- **STT:** Faster Whisper in-process; alternatively Whisper.cpp HTTP endpoint or subprocess binary. Model/service startup is handled in part by [`scripts/run_simulation.py`](../scripts/run_simulation.py).
- **TTS:** eSpeak executable or Piper/ONNX Runtime; optional ffmpeg processing for audio normalization/style.
- **Vision:** OpenCV DNN loads ONNX YOLO model; JPEG decoding and inference happen in process.
- **Web:** Python `http.server.ThreadingHTTPServer` on `127.0.0.1:7860` and a WebSocket endpoint on `127.0.0.1:7861` for realtime UI updates. These are browser-to-local-simulator links; cloud provider API calls remain HTTPS.
- **Memory:** Python SQLite; configurable path or `:memory:`.
- **Workflow:** LangGraph state graph; Pydantic and `jsonschema` enforce output contracts.

These integrations are local software/service boundaries. They do not establish physical mic, camera, UART, MQTT, broker or MCU behavior.

## 9. Tests and Coverage Mapping

| Test file | Main source areas |
|---|---|
| [`tests/test_workflow.py`](../tests/test_workflow.py) | Graph routing/retry, simulated ACK, state and request-driven vision |
| [`tests/test_safety.py`](../tests/test_safety.py) | Parser, validation, dispatcher revalidation and batch preflight |
| [`tests/test_voice_and_audit.py`](../tests/test_voice_and_audit.py) | Semantic audit, VoiceGate and voice workflow/API behaviors |
| [`tests/test_integrations.py`](../tests/test_integrations.py) | LLM/STT boundaries, schema and evaluation helper behavior |
| [`tests/test_end_to_end.py`](../tests/test_end_to_end.py) | Simulator/workflow integration, audio preparation and timing data |
| [`tests/test_camera.py`](../tests/test_camera.py) | Camera lifecycle, generation checks, detector evidence and vision safety |
| [`tests/test_stt_decoder.py`](../tests/test_stt_decoder.py) | Decoder/rescoring invariants |
| [`tests/test_memory_and_voice.py`](../tests/test_memory_and_voice.py) | Conversation memory, prompt history and TTS behavior |

These mappings describe test intent based on source inspection; they do not claim that tests were run or that every branch is covered.

## 10. Hardware and Simulation Boundaries

- **IMPLEMENTED (simulation):** `MockFirmware` holds in-memory robot/smart-home state, checks its small simulated registry, records history, updates state on success and returns simulated status.
- Route arrays such as `Mini-PC → STM32A` and `Mini-PC → ESP32-S3 → ESP32-C3 → STM32B` are labels in mock results, not network or serial calls.
- **NOT IMPLEMENTED:** generic firmware transport abstraction, physical UART/MQTT dispatch, protocol framing, real ACK semantics, timeout/retry/idempotency contract and confirmed device registry.
- `dispatch()` is typed against `MockFirmware` and invokes its `supports()`/`execute()` methods. Replacing the mock with physical control would require an explicit architectural/API and protocol design; current dispatcher is not a hardware transport adapter.
- Intended hardware topology and unresolved MCU identity are recorded separately in [`info.md`](../info.md) and [`communication/README.md`](../communication/README.md). Those documents do not prove implementation.

## 11. Known Limitations and Technical Debt

- Prompt messages are built in `router_node()` and then built again by `LlamaClient.generate()`; the first list is not used by the LLM API call.
- CLI `--detections` is loaded only for an explicit vision request when the chosen camera observation is active; CLI itself does not activate camera, so providing the file alone may not feed it into context.
- Web `Simulator` combines HTTP-facing orchestration, jobs, audio normalization, voice gate, camera, model client, memory and firmware mock. Several dependencies are concrete classes rather than shared protocols.
- `dispatch()` and `MockFirmware` define a simulation-specific synchronous result contract; there is no interchangeable executor/ACK interface.
- Faster Whisper, Whisper.cpp HTTP and Whisper.cpp binary selection is contained in one function; a failed selected backend does not automatically fall back.
- Threaded web requests share simulator state. Most graph requests are serialized, but camera-control requests bypass the main simulator lock; `MockFirmware` itself has no state lock.
- Detection validation is explicit for CLI JSON; Web detections are created by `YoloDetector` and stored by `CameraSession`, whose `accept()` does not apply the `Detection` Pydantic model.
- TTS failures occur after `final_output` construction; `state.error` is set and memory records the turn, while the already-built user-facing JSON is not replaced with a TTS error response.

## 12. Source Navigation Index

| If investigating… | Start here |
|---|---|
| Request routing and retries | [`workflow/graph.py`](../workflow/graph.py), [`workflow/nodes.py`](../workflow/nodes.py) |
| State fields | [`workflow/state.py`](../workflow/state.py) |
| CLI/service startup and config | [`main.py`](../main.py), [`scripts/run_simulation.py`](../scripts/run_simulation.py), [`config/settings.py`](../config/settings.py) |
| Prompt/local route/LLM | [`ai/prompt_builder.py`](../ai/prompt_builder.py), [`ai/local_router.py`](../ai/local_router.py), [`ai/llama_client.py`](../ai/llama_client.py), [`config/prompts/`](../config/prompts/) |
| Output format and safety | [`core/parser.py`](../core/parser.py), [`core/validator.py`](../core/validator.py), [`config/coco_schema.json`](../config/coco_schema.json), [`ai/commands.py`](../ai/commands.py) |
| Simulated execution | [`core/dispatcher.py`](../core/dispatcher.py), [`simulation/mock_firmware.py`](../simulation/mock_firmware.py) |
| STT, voice and TTS | [`ai/whisper_engine.py`](../ai/whisper_engine.py), [`ai/stt_decoder.py`](../ai/stt_decoder.py), [`ai/voice_gate.py`](../ai/voice_gate.py), [`ai/tts_engine.py`](../ai/tts_engine.py) |
| Camera and detections | [`simulation/web.py`](../simulation/web.py), [`ai/camera.py`](../ai/camera.py), [`ai/yolo_engine.py`](../ai/yolo_engine.py), [`ai/vision.py`](../ai/vision.py) |
| Conversation memory | [`ai/conversation_memory.py`](../ai/conversation_memory.py) |
| Tests | [`tests/`](../tests/) and the mapping above |
| Hardware intent/status | [`info.md`](../info.md), [`communication/README.md`](../communication/README.md) |
