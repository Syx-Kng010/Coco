---
{"name":"termux-deployment","description":"Use when deploying, starting, troubleshooting, or investigating runtime and performance on Coco's Samsung Galaxy Z Flip5 Termux and Ubuntu proot environment."}
---

# Termux deployment and runtime

Use this Skill for Coco deployment, startup, runtime troubleshooting, and phone-specific performance work. Start with the Termux section of [README.md](../../../README.md), then inspect the relevant launcher/configuration below. For ordinary code changes, do not load this Skill.

## Runtime map

- Native shell: Termux ARM64. The repository is expected at `/data/data/com.termux/files/home/Coco`.
- Linux/Python environment: Ubuntu 24.04 entered through `proot-distro`. Python dependencies and `.venv-termux` belong to Ubuntu.
- `scripts/run_termux.sh` resolves the repository path, enters Ubuntu with the repo as working directory, sets environment variables and invokes `.venv-termux/bin/python` there.
- `scripts/run_simulation.py` starts the local simulator and model services. It launches `scripts/serve_llm.py`; that process uses `LLAMA_SERVER_BIN`, set by the Termux launcher to the native Termux `llama-server` path.
- Never execute `.venv-termux/bin/python` directly from native Termux. Use the repository launcher or the `proot-distro login ubuntu ...` form documented in README.

## Inspect before changing runtime

1. Check `git status --short`; preserve existing work.
2. Read the Termux README instructions and `project_context.md`. Inspect `scripts/run_termux.sh`, `scripts/run_simulation.py`, `scripts/serve_llm.py`, `config/settings.py` and the relevant model entries in `deploy/models.json`.
3. Identify which shell runs each command. Check the actual executable, repo path, `.venv-termux`, model files and hash/size manifest from the correct environment.
4. For startup, use the documented launcher. It runs in the foreground; `Ctrl-C` is handled by the runner, which closes the web server and stops child model processes. No background-service manager is configured by these scripts.
5. Inspect process state with utilities available in the current Termux/Ubuntu environment and inspect `logs/simulation-llama.log`; `logs/simulation-whisper.log` is created only for the optional whisper.cpp server path. Runner logs are append-mode and may contain private request data; redact before sharing.

The runner checks localhost ports **8080, 7860 and 8178** before starting, even when a Whisper server is not selected. A port bind failure is therefore a startup conflict to diagnose, not a reason to kill unrelated processes. It verifies pinned model files against `deploy/models.json` before launch. Missing or mismatched artifacts should be reported; downloading/replacing models requires user approval.

## Termux configuration and memory

`Settings.from_env()` reads project `.env` without overriding variables already present in the process environment. The Termux wrapper explicitly sets `LLAMA_SERVER_BIN`, `LLAMA_MODEL`, `PROMPT_VARIANT`, `FAST_ROUTER`, `WHISPER_MODEL`, `STT_BACKEND`, `STT_DECODER_LM`, `TTS_BACKEND`, `TTS_STYLE` and `MEMORY_PATH`. The user-facing wrapper overrides are `COCO_LLAMA_MODEL`, `COCO_WHISPER_MODEL` and `COCO_STT_DECODER_LM`; verify their defaults in the script before relying on them.

The current wrapper selects the small Termux profile, Piper `natural`, local fast router and `MEMORY_PATH=:memory:`. This differs from general `config/settings.py` defaults and `.env.example` (including `TTS_STYLE=cartoon` and persistent SQLite path). The Python memory code supports SQLite, but persistent memory is not active through this launcher. Do not change persistence or model/runtime settings silently.

Never print `.env`, auth files, tokens or credentials. When reporting configuration, include only the non-secret keys/values needed to reproduce a result and redact private data.

## Troubleshooting sequence

- **Python/import error:** confirm command is inside Ubuntu proot and uses `.venv-termux`; compare installed state with `requirements-simulation.txt`. Do not install or recreate environments without approval.
- **Missing model/dependency:** inspect runner error, configured path and pinned file size/hash. Do not invoke model-fetch scripts or change pins without approval.
- **`llama-server` exits or model load fails:** verify the native Termux binary path resolved from `$PREFIX` (or launcher fallback), executable presence, model path/hash, startup log and server process. Do not alter model, context, quantization or runtime versions as a trial fix.
- **Port conflict:** check listeners on 8080/7860/8178 using tools actually available in that environment; identify the owning process before acting. Do not terminate unrelated services.
- **Unexpected process exit:** compare runner output and append-only logs, then inspect Android/Termux and proot process state. Termux background limits or battery policy are possible causes, not facts until observed. The documented launcher is foreground; do not claim a persistent service is configured.
- **Memory/thermal pressure:** record device, model/runtime, thread setting, temperature/frequency when available, and the exact workload. Do not tune threads, model, context or inference settings without approval; keep WSL results separate from Z Flip5 measurements.
- **Path/permission error:** confirm the native repo path and the same resolved path as seen inside Ubuntu. Avoid recursive ownership or permission changes; surface the failing path and access context first.

## Safety and verification

The current application path may dispatch only to `MockFirmware`. Simulated state and ACKs are not real MCU execution. Do not infer physical UART/MQTT, microphone or camera support from a successful local run. Hardware transport changes require explicit approval.

Before recommending a deployment change, inspect current code/configuration and identify a read-only, environment-correct check. Report verified device behavior separately from likely causes. Do not run full benchmarks or modify runtime behavior as troubleshooting.