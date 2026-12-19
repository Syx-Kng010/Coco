# Cloud inference through Coco Router

Cloud AI replaces only the LLM inference call. The existing request path remains:

`microphone → wake gate → STT → Coco workflow/router → selected LLM backend → JSON parser → Schema v1.1 validator → Semantic Audit → MockFirmware dispatcher → response/TTS → conversation memory`

The browser sends voice and text requests over the persistent simulator WebSocket. Status, settings, memory, camera frames/status, job progress and TTS WAV transfers also use that socket. HTTP still serves the page and static assets and retains the old API routes for compatibility. The selector changes the server-side `CocoRouter`; browser JavaScript does not call providers or the Worker. `FAST_ROUTER` rules remain an earlier deterministic route and may answer a request without invoking either model. For LLM requests, the workflow snapshots the selected backend before inference; validation retries stay on that same backend.

The Termux launcher defaults `FAST_ROUTER=1` to preserve the Local fast path. When Cloud is selected, the workflow bypasses those deterministic rules and sends non-camera requests to the selected Cloud LLM. Local mode continues to use the fast router. Camera start/stop controls remain deterministic workflow operations in both modes.

Local uses `LlamaClient`. Cloud uses `CloudBackendClient` to call the configured Coco Worker URL over HTTPS, with the Coco device bearer token held only by the Python server. Groq credentials remain exclusively in Worker Secrets. Groq, YOLO and Google TTS adapters use their HTTPS REST endpoints; their provider-side protocols remain HTTPS because those configured APIs are request/response services. Browser-to-simulator WebSocket does not change provider-facing protocols. The response is parsed into a candidate JSON string, then enters the same `parse_output`, `validate_output`, `ai.commands.audit`, and `core.dispatcher.dispatch` path as Local AI. The dispatcher remains simulation-only and executes through `MockFirmware`.

The Worker URL, device ID and matching device token are held in the server's ignored `.env`; do not copy the token into browser settings or documentation. The Cloud selector is enabled only when Worker, Cloud STT and Cloud YOLO settings are present. The Worker health check must also succeed for automatic Cloud selection. The current Termux runtime reported Cloud configuration present and the health endpoint returned `ready` during troubleshooting; verify a live inference after restarting with the updated Cloud routing behavior.

The ignored server `.env` has mode `0600`. The application rejects non-HTTPS URLs, URL-embedded credentials/query strings, and paths other than `/v1/ai/fallback`. A Cloud request without complete configuration is rejected; it does not silently substitute a fake success. Cloud timeouts, quota responses, server failures, network/TLS errors and malformed envelopes are surfaced as workflow errors.

The Worker accepts bounded context from the same Coco conversation, including up to four recent turns and the approved `user_name` / `user_likes` facts, local time/weather status, and bounded camera detections when present. History remains context only and is never an authorization to replay commands. Sensor null/status values are preserved. Raw camera images, microphone audio and API credentials are not sent to the Cloud model.

## Live deployment verification (2026-12-17)

- Worker: `https://coco-cloud-backup.coco-cloud-backup-worker.workers.dev`
- Provider/model: Groq / `openai/gpt-oss-20b`
- `GET /v1/health` returned `ready`; one real request from the Simulation HTTP job path returned a Schema 1.1 candidate, passed Semantic Audit and executed `door_servo.open` in MockFirmware.
- `GROQ_API_KEY` and `COCO_DEVICE_TOKEN` exist as Worker Secrets; values are intentionally absent from this document. The matching Coco token is currently absent from the server-side ignored `.env`, so this workspace cannot authenticate to the deployed Worker.
- Local selector and existing deterministic route still pass. A live Local LLM health endpoint was not available on the audit host.
- Namespace IDs `731101` and `731102` could not be checked against every Worker in the account. The deployed rate-limit bindings are approximate per location. Sequential live probe requests did not produce a 429, so live enforcement at the configured threshold was not demonstrated; do not treat them as a strict quota or global concurrency control. The Worker mock-binding tests pass.

No firmware edit, real hardware connection or physical dispatch occurred. The default AI backend remains Local; physical transport remains disabled.

## Worker source update (2026-12-18; not deployed)

The local Worker source selects Groq `openai/gpt-oss-120b` and strict Structured Outputs. The previous live deployment still reported `openai/gpt-oss-20b`; deployment status has not been rechecked as part of this simulator fix. Candidate model measurements are in [the 2026-12-18 evaluation report](../reports/cloud-llm-stt-evaluation-20261218.md).
