# Cloud inference through Coco Router

Cloud AI replaces only the LLM inference call. The existing request path remains:

`microphone → wake gate → STT → Coco workflow/router → selected LLM backend → JSON parser → Schema v1.1 validator → Semantic Audit → MockFirmware dispatcher → response/TTS → conversation memory`

The browser continues to call the existing `/api/voice` and `/api/jobs` endpoints. The selector in the existing Simulation page changes the server-side `CocoRouter`; it does not call a provider or Worker from browser JavaScript. `FAST_ROUTER` rules remain an earlier deterministic route and may answer a request without invoking either model. For LLM requests, the workflow snapshots the selected backend before inference; validation retries stay on that same backend.

The Termux launcher defaults `FAST_ROUTER=1` to preserve the current local fast path. Set `COCO_FAST_ROUTER=0` when launching if a clear command must be sent to the selected LLM for a Cloud command test; this changes only that launch and does not alter the default.

Local uses `LlamaClient`. Cloud uses `CloudBackendClient` to call the configured Coco Worker URL, with the Coco device bearer token held only by the Python server. Groq credentials remain exclusively in Worker Secrets. The response is parsed into a candidate JSON string, then enters the same `parse_output`, `validate_output`, `ai.commands.audit`, and `core.dispatcher.dispatch` path as Local AI. The dispatcher remains simulation-only and executes through `MockFirmware`.

To enable the selector after the Worker endpoint has been provisioned and its matching device token configured, set these values in the server's uncommitted `.env` or environment:

```text
COCO_CLOUD_BACKEND_URL=
COCO_CLOUD_DEVICE_ID=
COCO_CLOUD_DEVICE_TOKEN=
COCO_CLOUD_TIMEOUT=30
```

The current server `.env` has the real endpoint and device values configured; it is ignored by Git and has mode `0600`. Do not copy its token into browser settings or documentation. The application rejects non-HTTPS URLs, URL-embedded credentials/query strings, and paths other than `/v1/ai/fallback`. A Cloud request without configuration is rejected; it does not silently substitute a fake success. Cloud timeouts, quota responses, server failures, network/TLS errors and malformed envelopes are surfaced as workflow errors. Neither endpoint URL nor provider identity is inferred when configuration is absent.

The Worker accepts bounded context from the same Coco conversation, including up to four recent turns and the approved `user_name` / `user_likes` facts, local time/weather status, and bounded camera detections when present. History remains context only and is never an authorization to replay commands. Sensor null/status values are preserved. Raw camera images, microphone audio and API credentials are not sent to the Cloud model.

## Live deployment verification (2026-12-17)

- Worker: `https://coco-cloud-backup.coco-cloud-backup-worker.workers.dev`
- Provider/model: Groq / `openai/gpt-oss-20b`
- `GET /v1/health` returned `ready`; one real request from the Simulation HTTP job path returned a Schema 1.1 candidate, passed Semantic Audit and executed `door_servo.open` in MockFirmware.
- `GROQ_API_KEY` and `COCO_DEVICE_TOKEN` exist as Worker Secrets; values are intentionally absent from this document. The matching Coco token is stored in the server-side ignored `.env` with mode `0600`.
- Local selector and existing deterministic route still pass. A live Local LLM health endpoint was not available on the audit host.
- Namespace IDs `731101` and `731102` could not be checked against every Worker in the account. The deployed rate-limit bindings are approximate per location. Sequential live probe requests did not produce a 429, so live enforcement at the configured threshold was not demonstrated; do not treat them as a strict quota or global concurrency control. The Worker mock-binding tests pass.

No firmware edit, real hardware connection or physical dispatch occurred. The default AI backend remains Local; physical transport remains disabled.
