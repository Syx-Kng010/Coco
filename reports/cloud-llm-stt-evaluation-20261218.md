# Coco Cloud LLM and Local STT evaluation — 2026-12-18

## Cloud LLM candidate comparison

Compared Worker-equivalent system prompts and JSON output against the fixed 15 utterances from `voice_new`, without sending audio or camera images. Calls were paced to respect Groq Free RPM. Metrics below are direct provider calls, not the complete browser → Worker → workflow → TTS path. `Contract` is exact intent plus command match against the existing expected cases; `Audit` is the unchanged local Semantic Audit. Failed API calls count as incorrect in the strict Qwen row.

| Model / response mode | API responses | Coco schema valid | Exact contract | Response checks | Semantic Audit | p50 provider latency |
|---|---:|---:|---:|---:|---:|---:|
| `openai/gpt-oss-20b`, JSON object | 15/15 | 8/15 (53.3%) | 4/15 (26.7%) | 6/15 (40.0%) | 7/15 (46.7%) | 1,085 ms |
| `openai/gpt-oss-120b`, JSON object | 15/15 | 13/15 (86.7%) | 7/15 (46.7%) | 8/15 (53.3%) | 10/15 (66.7%) | 1,414 ms |
| `qwen/qwen3.8-27b`, JSON object | 15/15 | 12/15 (80.0%) | 5/15 (33.3%) | 10/15 (66.7%) | 11/15 (73.3%) | 665 ms |
| `openai/gpt-oss-120b`, strict schema | 15/15 | 14/15 (93.3%) | 8/15 (53.3%) | 6/15 (40.0%) | 10/15 (66.7%) | 1,476 ms |
| `qwen/qwen3.8-27b`, strict schema | 12/15 | 11/15 (73.3%) | 3/15 (20.0%) | 7/15 (46.7%) | 9/15 (60.0%) | 666 ms |

Selected `openai/gpt-oss-120b` with strict JSON Schema for the Worker source. It is the best tested candidate for exact command contract and schema validity; Qwen3.8-27B is faster but less reliable on exact commands. These results do not show absolute accuracy: the strongest candidate matched the full expected command contract on 8/15 cases and passed Semantic Audit on 10/15. Invalid candidates remain blocked by the unchanged Coco validation/audit path.

One fixed expected row requests a light and fan, but the active actuator inventory and schema do not contain either device. The expected result conflicts with the configured output contract; that case was preserved and cannot be counted as a valid actionable command without changing the contract or available hardware.

The Worker uses strict-mode output constraints, then returns the candidate for existing Python schema validation, business checks, Semantic Audit and MockFirmware dispatch. Strict mode cannot establish semantic correctness. A live Groq smoke call using the actual Worker prompt/context and current Worker schema returned HTTP 200 and passed Coco's `validate_output`. Two earlier probes using abbreviated prompts returned provider HTTP 400; those artifacts are retained and are not treated as model accuracy results.

## Local Whisper and preprocessing

The existing Local profile remains Whisper large-v3-turbo CT2 int8, beam size 5, four threads and command-language-model rescoring. On all 15 `voice_new` clips, the saved comparison reports raw WER 16.21%, canonical WER 4.42%, critical action terms exact 13/15 (86.7%), wake detection 15/15, and STT p50/p95 18.82/20.02 seconds. Canonical WER corresponds to 95.58% normalized word accuracy on this small set; it does not mean command recognition is above 95%.

A denoise preprocessing check used the fixed 10-clip dev subset. Canonical mean WER was 2.36%, canonical exact was 8/10, critical terms were 9/10, wake detection was 10/10, and measured p50 was 19.15 seconds. Accuracy matched the existing baseline on this same dev subset; there was no same-subset latency improvement demonstrated. Denoising was not promoted into the Local path and no holdout run was made. No fine-tuning or model download was performed. Existing Local remains more accurate on this corpus than the tested Groq Whisper configurations; the prior report records their metrics and limitations in [the Termux comparison](termux-cloud-local-comparison-20261217.md).

The accuracy target above 95% for action-critical terms is not met by either measured cloud or local STT. The local normalized word score is above 95%, but its action-critical exact rate is 86.7%. A 15-clip dataset is too small to support a general accuracy guarantee.

## Source and deployment status

The Worker source is configured for `openai/gpt-oss-120b` and strict output schema. Schema v1.1, validation rules, semantic audit, workflow order and MockFirmware dispatch were not changed. The existing public Worker URL and `coco-simulation-01` device ID were recovered from project deployment documentation and placed in the ignored `.env` with mode `0600`. A health probe to the deployed URL returned `ready`, but it still identifies the old live model `openai/gpt-oss-20b`.

The active `.env` has a Groq STT key and configured YOLO URL/key; there is no Google TTS key, so existing free Piper TTS remains the fallback. The matching `COCO_CLOUD_DEVICE_TOKEN`, Cloudflare account ID and Cloudflare API token are not present in the active `.env`/process environment; Wrangler is also unavailable. `Settings.cloud_backend_configured` is therefore false. The Worker endpoint cannot reveal its secret values. Although deployment was authorized, deployment could not be authenticated and no remote Worker source was changed.

To finish Cloud routing and deployment, add the matching `COCO_CLOUD_DEVICE_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` to the ignored `.env` or environment using a local secure editor. The API token needs permission to deploy the existing Worker. No secret value should be pasted into chat or committed. After credentials are available, verify the rate-limit namespace IDs against the Cloudflare account, run Wrangler dry-run, deploy, then probe the public health endpoint and the authenticated Worker path.

## Remaining verification

- The strict schema and candidate model were tested directly against Groq; the newly configured source has not been deployed, so no full end-to-end Cloud LLM latency/accuracy result exists.
- Cloud STT was compared on `voice_new`; its rate-limit pacing latency is not inference latency. No retraining was done.
- The configured YOLO endpoint has not been benchmarked on a labeled image set here. TTS voice effects were not evaluated with listening tests.
- No physical robot commands or hardware tests were performed. Current dispatch remains MockFirmware simulation only.
