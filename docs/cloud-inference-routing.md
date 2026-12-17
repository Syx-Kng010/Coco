# Cloud inference through Coco Router

Cloud AI replaces only the LLM inference call. The existing request path remains:

`microphone → wake gate → STT → Coco workflow/router → selected LLM backend → JSON parser → Schema v1.1 validator → Semantic Audit → MockFirmware dispatcher → response/TTS → conversation memory`

The browser continues to call the existing `/api/voice` and `/api/jobs` endpoints. The selector in the existing Simulation page changes the server-side `CocoRouter`; it does not call a provider or Worker from browser JavaScript. `FAST_ROUTER` rules remain an earlier deterministic route and may answer a request without invoking either model. For LLM requests, the workflow snapshots the selected backend before inference; validation retries stay on that same backend.

The Termux launcher defaults `FAST_ROUTER=1` to preserve the current local fast path. Set `COCO_FAST_ROUTER=0` when launching if a clear command must be sent to the selected LLM for a Cloud command test; this changes only that launch and does not alter the default.

Local uses `LlamaClient`. Cloud uses `CloudBackendClient` to call the configured Coco Worker URL, with the Coco device bearer token held only by the Python server. Groq credentials remain exclusively in Worker Secrets. The response is parsed into a candidate JSON string, then enters the same `parse_output`, `validate_output`, `ai.commands.audit`, and `core.dispatcher.dispatch` path as Local AI. The dispatcher remains simulation-only and executes through `MockFirmware`.

The public Worker URL and device ID are already set in the server's ignored `.env`. To enable authenticated Cloud routing, add the matching device token there:

```text
COCO_CLOUD_DEVICE_TOKEN=
COCO_CLOUD_TIMEOUT=30
```

The ignored server `.env` has mode `0600`. The public Worker URL and `coco-simulation-01` device ID were recovered from project deployment documentation and placed in that file. The matching `COCO_CLOUD_DEVICE_TOKEN` is absent, so `Settings.cloud_backend_configured` remains false and the simulator cannot yet authenticate to the Worker. Do not copy tokens into browser settings or documentation. The application rejects non-HTTPS URLs, URL-embedded credentials/query strings, and paths other than `/v1/ai/fallback`. A Cloud request without complete configuration is rejected; it does not silently substitute a fake success. Cloud timeouts, quota responses, server failures, network/TLS errors and malformed envelopes are surfaced as workflow errors.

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

The local Worker source selects Groq `openai/gpt-oss-120b` and strict Structured Outputs. The previous live deployment still reports `openai/gpt-oss-20b`; deployment is pending because Cloudflare API credentials/account ID and the matching local device token are unavailable in the current environment. The endpoint and device ID are present in the ignored `.env` with mode `0600`, but `Settings.cloud_backend_configured` is false until the matching token is added. Candidate model measurements are in [the 2026-12-18 evaluation report](../reports/cloud-llm-stt-evaluation-20261218.md).
