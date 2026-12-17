# Coco Cloud fallback Worker (P4)

This directory contains the Cloudflare Worker source and deployment configuration. Deployment URL and secret readiness are environment-specific; do not assume a live endpoint from this source tree. `DEVICE_ID` is `coco-simulation-01` for the Coco Simulation server and must match `COCO_CLOUD_DEVICE_ID` there.

## API

- `GET /v1/health`: reports whether the required Worker configuration is present. A `ready` result means configured, not that the provider endpoint, account quota, or model availability has been checked.
- `POST /v1/ai/fallback`: requires JSON, `Authorization: Bearer <COCO_DEVICE_TOKEN>`, and a matching `device_id`. Requests use `schema_version: "1.1"`, an opaque `request_id`, `user_input.text`, optional allowlisted Coco context, and optional `timeout_ms`.

Success returns `request_id`, `status`, `provider`, `model`, and parsed JSON in `structured_output`. The Worker does not claim that output is schema-valid; Coco must run the normal parser, Schema v1.1 validator, Semantic Audit and dispatcher checks. Never route this candidate directly to firmware. Error responses use `request_id`, `status: "error"`, `error_code`, and a non-sensitive message.

The Worker limits request bodies to 8 KiB and user text to 1,500 characters, validates the device token and ID, allows only known context fields, sets a bounded provider deadline, and does not retry provider requests. It maps provider 429, 5xx, timeout, network and malformed-response failures to structured errors. The Coco Router integration sends bounded recent conversation turns, approved memory facts, local time and detector metadata when present; these do not authorize replaying commands. Raw audio and camera frames are not sent. No request, provider response, token or key is logged. Groq's provider API key is stored only in Worker Secrets. The matching Coco device token is a Worker Secret and must also be supplied to the Python server through an uncommitted secret store; it must never appear in browser code, firmware, MQTT or logs.

## Worker request rate limits

The authenticated, device-matched, schema-valid fallback request is keyed by its configured `device_id` and checked against two independent Cloudflare Workers Rate Limiting bindings:

| Binding | Limit | Namespace ID |
| --- | ---: | ---: |
| `RATE_LIMITER_10S` | 2 requests / 10 seconds | `731101` |
| `RATE_LIMITER_60S` | 4 requests / 60 seconds | `731102` |

If either binding rejects, the Worker returns HTTP 429 with `error_code: "device_rate_limited"` and does not call Groq. It omits `Retry-After`: these bindings do not provide an exact reset time. Authentication, device ID and request validation happen before either limiter. Groq completion cap is 768 tokens to support the shared 1,500-character response limit; provider requests are never retried.

Cloudflare requires each `namespace_id` to be a positive integer represented as a string and unique in the account. The IDs above are proposed configuration values; verify that neither is already used by another Worker in this Cloudflare account before deployment. No account lookup or resource creation was performed for this change.

These bindings are approximate counters scoped separately to each Cloudflare location, with asynchronous updates. Requests can exceed the configured thresholds, including during concurrent requests and across locations. The two limiter checks are not an atomic transaction; when one rejects, the other may still record the valid request. This is request-rate protection, not a strict global concurrency gate or a Groq organization-wide budget. It does not reserve or measure Groq RPM/RPD/TPM/TPD. Groq remains authoritative for its own quota and may return 429; the Worker maps that to `quota_exhausted` without retrying. Workers Free availability and exact behavior must be confirmed for the account at deployment time; no Cloudflare plan feature beyond the configured binding is assumed here.

`MODEL_ID` and `PROVIDER` are Worker configuration variables. The source configuration now selects Groq `openai/gpt-oss-120b` and sends a strict Structured Outputs schema for the existing Schema 1.1 envelope. The strict schema constrains JSON shape and command fields; the Python application still performs its full Schema 1.1 validation, business checks, Semantic Audit and dispatch checks. It does not guarantee that a proposal matches the user's meaning. Groq documents this model at about 500 tokens/second, with a Free-plan base limit of 10 RPM, 100 RPD, 8K TPM and 200K TPD; actual account limits may differ. The Worker propagates provider 429 and does not retry.

## Readiness gates

Previously documented deployment: `https://coco-cloud-backup.coco-cloud-backup-worker.workers.dev`, model `openai/gpt-oss-20b`. A live health probe during the 2026-12-18 evaluation returned `ready` for that older deployed version. The local source has since been changed to `openai/gpt-oss-120b` and strict Structured Outputs, but that revision has not been deployed. The local `.env` now contains the recovered public endpoint and device ID with mode `0600`; its matching device token and Cloudflare deployment credentials are absent. The Cloudflare account's Groq quota and uniqueness of namespace IDs `731101` and `731102` are not independently verified. The configured rate limits remain approximate per location and do not provide a strict global quota/concurrency guarantee. Keep tokens in the Python server environment; never expose them to browser code.

Use `npm test` for offline tests with mocked provider responses and mocked limiter bindings. These tests do not contact Groq or Cloudflare and do not establish live Cloudflare counter or concurrency behavior. The Wrangler CLI must be version 4.36.0 or newer for Rate Limiting bindings. Run `npx wrangler deploy --dry-run` to validate the local build; run `deploy` only with explicit deployment approval.

References: [Groq models](https://console.groq.com/docs/models), [Groq rate limits](https://console.groq.com/docs/rate-limits), [Cloudflare Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/), [Cloudflare rate limiting bindings](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/).
