# Coco — Project Context

Last updated: 2026-12-17

## Project and current status

Coco is a local AI companion and IoT robot project. The Galaxy Z Flip5 is intended to serve as its Mini-PC. The current Python application is simulation-first; physical hardware control is not enabled.

**Evidence baseline:** [Termux end-to-end report](reports/termux-e2e-20261213.md), updated 2026-12-14. Dated measurements and tests below describe that report snapshot, not the present working tree. No real-hardware behavior is claimed.

## Architecture and boundaries

### Intended hardware architecture

- Mini-PC: Galaxy Z Flip5.
- Robot controller STM32A; robot communication gateway ESP32-S3.
- Smart-home communication node ESP32-C3; smart-home controller STM32B.
- Planned links include UART, Wi-Fi and MQTT, with possible Node-RED/InfluxDB integration. See [info.md](info.md) and [communication/README.md](communication/README.md). These links and integrations are not verified physical transports.
- The MCU identity is unresolved: `info.md` names STM32F103C6T8, while another project reference names STM32F103C8T6. Do not choose between them without authoritative hardware evidence.

### Implemented and simulated software

The workflow accepts text or prerecorded WAV, builds context, allows `CocoRouter` to select Local or configured Cloud inference, then sends either candidate through the same parser, Output Schema v1.1 validator, Semantic Audit, `MockFirmware` dispatcher, response and optional Piper TTS. The existing Simulation UI selects the inference backend without replacing voice capture, wake/STT, runtime, memory or TTS. The mock firmware updates simulated state and returns simulated ACKs; this is not MCU execution. The Cloudflare Worker is deployed at the `workers.dev` URL recorded in the Cloud inference document; a real Cloud inference has passed through Schema 1.1, Semantic Audit and MockFirmware. The server `.env` contains its endpoint/device configuration and is ignored; live Cloud behavior and rate-limit caveats are documented separately. See [Output Schema v1.1](docs/output-schema-v1.1.md) and [Cloud inference routing](docs/cloud-inference-routing.md).

`main.py` is a CLI entry point. `scripts/run_simulation.py` starts the local web simulator and its selected model services. The UI and CLI use the Python workflow. A navigation map is in [docs/architecture-map.md](docs/architecture-map.md).

### Safety boundary

LLM output is untrusted. It must pass strict parsing, schema and business validation, then semantic audit. The dispatcher validates again before sending commands to the mock firmware. Successful user-facing command completion depends on simulated execution results; model text is never an ACK. Camera use is request-driven; detections are evidence, not instructions. Do not introduce direct model-to-hardware control or assume a physical camera/transport from fixtures or simulation.

Smart-home commands are limited to `door_servo` and `water_pump`; sensors are read-only, and fan/light actuation is not in the inventory. Servo angle limits, pump water-level safety confirmation and pump runtime configuration are absent by default, so those operations fail closed. Physical dispatch remains unimplemented.

## Verified snapshot and environment

The referenced Termux report records verification on a Samsung Galaxy Z Flip5: Android ARM64 with native Termux, Ubuntu 24.04 via `proot-distro`, Python 3.12 and `.venv-termux` inside Ubuntu, native Termux `llama-server`, faster-whisper/CTranslate2, Piper and YOLOv8n. It records an HTTP voice smoke test, simulated workflow/ACK and generated TTS WAV. Physical UART/MQTT, microphone and camera integration are not established by those results.

The report records 121 tests passed, Python compilation passed and `git diff --check` passed at its snapshot. Re-run relevant checks after code changes; these results do not attest to the current tree.

Termux launcher: `scripts/run_termux.sh`. Its recorded defaults are Qwen3 0.6B, Whisper small, Piper natural, YOLOv8n, local fast router and in-memory conversation storage. Benchmark settings may differ. The launcher enters Ubuntu through `proot-distro`; do not run `.venv-termux/bin/python` from native Termux.

The Python memory implementation supports SQLite at `data/memory/coco.sqlite3` by default (overridable with `MEMORY_PATH`), retains up to 200 turns, and limits prompt history to four recent turns/about 1,200 characters. It does not authorize replay of stored commands. The Termux launcher sets `MEMORY_PATH=:memory:`, so persistent SQLite memory is not active through that launcher by default. See the [voice and memory report](reports/context-voice-20261212.md) for the UI behavior and dated details.

## Benchmark evidence

The referenced report records these Galaxy Z Flip5 measurements:

| Configuration | Workflow accuracy | Normalized WER | E2E p50 / p95 |
|---|---:|---:|---:|
| Whisper small + Qwen3 0.6B | 8/15 | 26.0% | 8.86 / 25.02 s |
| Whisper Turbo + decoder LM + Qwen3 0.6B | 13/15 | 4.42% | 24.64 / 31.29 s |
| Reference transcript + Qwen3 0.6B | 14/15 | — | 62 ms / 4.60 s |

The Turbo E2E snapshot also records critical terms 13/15, wake recall 15/15, valid ACK and TTS WAV 100%, three LLM calls over 45 requests, and no runtime request errors. STT-only Turbo greedy WER was 5.99%; Turbo plus decoder LM WER was 4.42% with increased processing time. Conditions differ, so these are not a direct E2E A/B comparison. The corpus has 15 WAV samples and does not establish general Vietnamese accuracy.

Original artifacts are preserved under `evaluation/results/termux-small-20261213/`, `termux-turbo-20261213/`, `termux-turbo-reference-20261214/` and `termux-stt-8threads-20261214/`. Read their manifests and report before repeating experiments; never overwrite original evidence.

## Decisions, limitations and active work

- Use one LLM inference for a clear single command; do not add an agentic loop for simple commands.
- Python owns parsing, schema/business validation, dispatch and ACK handling. Keep one structured output contract.
- Camera remains request-driven. Physical UART/MQTT stays disabled.
- Compare models on equivalent cases/configurations; report p50/p95 and separate STT, semantics, safety, ACK, TTS and end-to-end metrics. Do not change baseline cases or extrapolate measurements.
- Model selection is not final. Qwen3 0.6B is the Termux launcher default; a targeted Qwen3 1.7B evaluation was not completed.
- Reported STT confusions include “đèn/điện” and “Messi/Missy”. The 0.6B model failed the Messi semantic question even with a reference transcript. STT is the main latency bottleneck in the cited Turbo E2E run; thermal conditions can affect results.
- Physical UART framing/checksum, ACK timeout/retry/idempotency, MQTT topic contract, physical device registry, real dispatch, production supervision, physical mic/camera and full Node-RED/InfluxDB integration are unverified or not enabled.

Active tasks from the report:
1. Complete only the targeted Qwen3 1.7B Messi reference-transcript evaluation; measure cold and warm inference separately.
2. Compare STT decoder/thread settings under recorded thermal conditions; focus on failed phrases.
3. Expand Vietnamese evaluation for names, ambiguous words, numbers, directions and device commands without rewriting uncertain transcripts into commands.
4. Keep STT, semantic correctness, command safety, ACK, TTS and latency metrics separate; preserve baselines.
5. Treat hardware integration as a later, explicitly approved phase. First verify MCU identity and device registry, then define protocols and tests before enabling transports.

## Session handoff

1. Run `git status --short` and preserve existing work.
2. Read this context, then only the relevant README section, architecture/communication note, source modules and targeted tests.
3. Check report/manifests before repeating a benchmark.
4. Use environment-correct commands from [README.md](README.md). On the phone, run Python via `proot-distro login ubuntu`; never invoke `.venv-termux/bin/python` directly in native Termux.
5. Run the smallest relevant verification. After changes inspect `git diff`, `git diff --check` and `git status --short`; report what actually ran.
