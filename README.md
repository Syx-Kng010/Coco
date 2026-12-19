# Coco local workflow

Coco is a local AI companion and robot software project. The current application is a **simulation harness**: commands are validated and executed by mock firmware, not physical controllers. See [project context](project_context.md), [architecture map](docs/architecture-map.md), [intended hardware design](info.md) and [communication status](communication/README.md).

The active AI output contract is [Output Schema v1.1](docs/output-schema-v1.1.md). Sensor telemetry has a separate schema and is never emitted as actuator commands.

The existing Simulation UI can select Local AI or Cloud AI for the inference step. Microphone capture, wake/STT, Coco workflow, TTS, conversation memory, Schema v1.1 validation, Semantic Audit and MockFirmware remain in the same runtime. Cloud inference uses a server-side Worker endpoint; credentials stay in the ignored `.env` and must not be added to browser code, firmware, Git or documentation. The Termux runtime currently reports the Worker, Cloud STT and Cloud YOLO configuration as present, and the Worker health check returned ready. Cloud mode now bypasses Termux's default Local fast-router rules so a selected Cloud request reaches the Cloud LLM; a live inference through the updated UI still needs a post-restart verification. Piper remains the free local TTS fallback with a separate Roro pitch effect. See [Cloud inference integration](docs/cloud-inference-routing.md) for current status and rate-limit caveats.

## Galaxy Z Flip5: Termux + Ubuntu proot

The application Python runtime is Python 3.12 inside Ubuntu 24.04 ARM64 via `proot-distro`. `llama-server` runs as a native Termux binary. Do not invoke `.venv-termux/bin/python` directly from native Termux.

Initial setup from the repository root (package installation/model download shown here are setup operations):

```sh
pkg install -y proot-distro llama-cpp
proot-distro install ubuntu:24.04
proot-distro login ubuntu -- bash -c 'apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 python3-venv python3-pip ffmpeg espeak-ng libgomp1 libsndfile1 git ca-certificates'
proot-distro login ubuntu -w "$PWD" -- /usr/bin/python3 -m venv "$PWD/.venv-termux"
proot-distro login ubuntu -w "$PWD" -e PATH=/usr/bin:/bin -- "$PWD/.venv-termux/bin/python" -m pip install -r requirements-simulation.txt
python scripts/fetch_models.py qwen3-0.6b whisper-small-config-json whisper-small-model-bin whisper-small-tokenizer-json whisper-small-vocabulary-txt piper-vi piper-vi-config yolov8n
```

Start the simulation service:

```sh
sh scripts/run_termux.sh --stt-threads 4
```

The launcher selects Qwen3 0.6B, Whisper large-v3-turbo int8 with local command-language-model rescoring, Piper gentle style, YOLOv8n, the local fast router and in-memory conversation storage. It dispatches only to simulation. For a Cloud command test that must reach the selected LLM, start with `COCO_FAST_ROUTER=0 sh scripts/run_termux.sh --stt-threads 4`; the default remains `1`, preserving the Local fast path. Cloud selector credentials must be configured in the server-side `.env` inside the shared repository; the Termux launcher does not invent or expose credentials. The launcher’s `TTS_STYLE=gentle` and `MEMORY_PATH=:memory:` override general settings; persistent SQLite memory is therefore not the Termux launcher default. See the [2026-12-17 Termux comparison](reports/termux-cloud-local-comparison-20261217.md) for measured Qwen results and Whisper accuracy profile.

When the service is ready, open `http://127.0.0.1:7860` in a browser and grant microphone permission if using voice input. The UI uses a loopback WebSocket on port 7861 for job progress and camera frames, with HTTP fallback; upstream cloud provider calls retain HTTPS. Say “cô cô” to pass the wake gate; it checks local STT text, not a dedicated acoustic keyword model. Camera use is request-driven and its session expires after 30 seconds. A UI/fixture test does not verify the phone’s physical camera path.

For the Termux E2E measurement procedure, first start the service and use a separate terminal:

```sh
proot-distro login ubuntu -w "$PWD" -e PATH=/usr/bin:/bin -- "$PWD/.venv-termux/bin/python" scripts/benchmark_end_to_end.py --voice-only --reset-memory --output evaluation/results/termux-rerun --repeats 3
```

`--reset-memory` clears conversation state for each benchmark case; use an isolated benchmark service. See the [Termux report](reports/termux-e2e-20261213.md) and its manifests before repeating measurements. Do not overwrite original results.

## WSL development

WSL uses its own `.venv` and configuration; it is not the phone runtime. Bootstrap with `bash scripts/bootstrap_wsl.sh`, configure `.env` for the available pinned models as described in `.env.example`, then start the simulator, for example:

```bash
.venv/bin/python scripts/run_simulation.py
```

For local unit checks in that environment:

```bash
.venv/bin/python -m pytest -q
```

WSL CPU, memory, audio and timing results do not establish Z Flip5 performance. The [workflow report](reports/workflow-e2e-20261212.md) and [STT report](reports/khang1prompt-final-20261212.md) retain dated results and conditions. Environment defaults are configuration-specific: `.env.example` selects `TTS_STYLE=cartoon`, while the Termux launcher explicitly selects `natural`.

## CLI and audio input (configured WSL/Linux virtualenv)

With the configured Python environment and model service available, `main.py` accepts text or a prerecorded mono 16 kHz PCM16 WAV (up to 30 seconds):

```bash
.venv/bin/python main.py --text 'Lùi lại 10 cm' --report output/last-run.json
bash scripts/normalize_audio.sh input.m4a data/audio/input.wav
.venv/bin/python main.py --audio data/audio/input.wav --tts output/reply.wav
```

`main.py` prints one Coco JSON object to stdout; timings, usage and resource data go to the optional report. Camera detections are used only for an explicit vision request; test fixtures do not prove physical camera integration.

## Evaluation and operational references

- Fixed evaluation cases: `evaluation/test_cases.json` (45 cases) and `evaluation/workflow_extra_cases.json` (12 additions). Do not alter expected outputs to improve results.
- Evaluation and performance tools: `evaluation/`, `benchmark/`, `scripts/benchmark_*.py`. Read each manifest and report for its conditions before running.
- Model/runtime pins: `deploy/models.json`, `deploy/runtime-lock.json`; do not change pins without review.
- Termux launcher: `scripts/run_termux.sh`. WSL bootstrap: `scripts/bootstrap_wsl.sh`. Ubuntu bootstrap: `scripts/bootstrap_ubuntu.sh`.
- No real UART/MQTT hardware dispatch is enabled; see [communication documentation](communication/README.md).
- The persistent-memory, voice-style and idle-sound behavior is described in the dated [voice and memory report](reports/context-voice-20261212.md); Termux launcher overrides are documented above.

### Historical procedures omitted from this quick start

The former WSL model/resource profile, detailed browser/VAD/camera procedure and benchmark invocations are preserved as dated snapshots in [khang-workflow](reports/khang-workflow-20261212.md), [workflow E2E](reports/workflow-e2e-20261212.md) and [STT evaluation](reports/khang1prompt-final-20261212.md). Treat their settings and service commands as historical; verify current scripts/configuration before reuse. The former AWS/VM provisioning walkthrough is obsolete as an application setup recipe: it required separately supplied cloud credentials/resources and is not part of local Termux or WSL setup. The infrastructure reference remains under `deploy/aws/`.
