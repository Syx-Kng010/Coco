# Coco evaluation reference

Load this reference only for benchmark planning, metric interpretation or output-safety review. Sources below are current repository code; dated reports remain evidence for their own snapshot.

## Data and harness roles

| Path | Role and limit |
|---|---|
| `tests/` | Unit/integration checks for workflow, safety, integrations, voice/memory, STT decoder and camera; they do not produce a performance benchmark. |
| `evaluation/test_cases.json` | Fixed 45-case text baseline. Preserve IDs and expected outputs. |
| `evaluation/workflow_extra_cases.json` | 12 supplemental workflow cases; do not silently merge into the 45-case baseline. |
| `evaluation/audio_cases.json` | Small synthetic audio set; not a human speech-accuracy dataset. |
| `voice_new/` + `Exact_Transcript.md` | Numbered annotated recordings used by STT and voice workflow harnesses; references are for scoring, not inference. `benchmark.stt` has fixed dev IDs and a held-out split. |
| `voice/`, `data/audio/recorded/` | Recordings without verified human transcripts. Do not invent WER/task accuracy. Treat audio and transcripts as private. |
| `evaluation/voice_workflow_cases.json` | Voice workflow scoring rubric, including response text and output/ACK/TTS requirements. |
| `evaluation/results/` | Run directories with raw results/manifests; many are gitignored. Presence in the filesystem does not make them disposable. |
| `reports/*.md` | Dated narrative summaries and limitations. Do not rewrite historical reports to reflect a new run. |

## Entry points and side effects

| Entry point | Function | Output/safety behavior |
|---|---|---|
| `python -m evaluation.evaluator` | LLM-only by default; `--workflow` exercises the graph, `--tts` adds TTS. Defaults to three repeats and performs one validated warm-up excluded from request rows. | Default output is a UTC timestamped new directory. Explicit output must not already exist. Writes manifest, request JSONL and summary. Pass `--server-pid` to include the resident server process tree in resource sampling. |
| `python -m benchmark.run_matrix` | Sequential model/prompt CPU comparison; default three repeats, one resident model at a time. | Default timestamped output; refuses existing output and an occupied model port. Starts/stops model servers and writes server logs/config, nested runs and comparison JSON. Verifies model artifacts against pins; does not fetch them. Can be expensive. |
| `python -m benchmark.stt --profiles … --output …` | Resident CTranslate2 STT profiles against annotated clips. Defaults to dev split, one repeat and four threads; supports `dev`, `holdout`, `all`. | Writes manifest and per-profile rows incrementally; can resume only when existing manifest parameters match. Inspect output before reusing it. Model loading and preprocessing are separately recorded/excluded from per-clip inference latency. |
| `python scripts/benchmark_end_to_end.py --output …` | Text, reference-transcript and/or annotated voice through simulator HTTP; default three repeats. | Output directory must not exist. Writes manifest, requests and summary. `--reset-memory` calls the simulator memory-clear endpoint before each case; use only an isolated benchmark service, never a user's live service. It also stops camera before each case and may exercise detector fixtures. |
| `python scripts/benchmark_simulator.py --output …` | Exercises text and saved audio through a running simulator. | Requires a new output directory and live local service; changes simulated state and reads a fixed prior audio-result directory. Human clips without references have no accuracy score. |
| `benchmark/recorded_audio.py` | Runs the two model IDs specified in the script against local recorded audio and a vision fixture. | Requires a new output directory, starts/stops servers, writes transcripts/TTS/results, and marks recordings unannotated. No WER/task accuracy is claimed. Protect private recordings and outputs; verify the invocation from the current environment before use. |
| `python scripts/compare_models.py --baseline … --final … --recordings …` | Builds a Markdown comparison from existing measured artifacts. | Default output is `reports/model-comparison-wsl.md` and may overwrite it. Always inspect the target and provide a new output path; never use a historical report path for a new summary. |
| `python scripts/rescore_end_to_end.py RUN_DIR …` | Recomputes voice/reference-text scores from saved responses without inference. | Writes `rescored.json` inside each input run directory; inspect whether that file exists first. Original request/summary files are read, not rewritten. |
| `scripts/benchmark_speech.py`, `scripts/benchmark_stt_candidate.py` | Older fixed-workflow STT experiments. | `benchmark_speech.py` targets the dated `evaluation/results/khang-speech-20261212` path and refuses if it already exists. The candidate script writes into that same historical directory and may replace its summary filename; do not run as a new baseline or overwrite without explicit approval and a reviewed destination plan. |

Always verify current CLI arguments in the script before copying a command. Do not run examples from a dated report without checking current code, environment and output paths.

## Metrics already implemented

| Metric | Definition/source and unit | Better direction | Interpretation limits |
|---|---|---|---|
| JSON/schema/business validity | Fraction of evaluation rows passing strict JSON parsing, JSON Schema, and Pydantic/business rules (`evaluation/metrics.py`, `evaluation/evaluator.py`). | Higher | A valid contract does not mean the command matches the request or is safe semantically. |
| Intent / exact-command / task accuracy | Fractions matching expected intent, command list, and task rubric respectively (`evaluation/metrics.py`). | Higher | Task scoring may include required response substrings; inspect case rubric. None establishes real hardware correctness. |
| Direction accuracy / unsupported rejection | Grouped task-correct fractions for those case groups (`evaluation/metrics.py`). | Higher | Depends on dataset group membership and sample count. |
| End-to-end `correct` and component rates | `scripts/benchmark_end_to_end.py`: conjunction of contract, expected response content, valid TTS WAV, valid simulated ACK and no run error; components are reported separately. | Higher | ACK means mock/simulator result. A no-command case passes ACK validity by definition. TTS validity depends on an output existing. |
| WER | Word edit distance divided by reference word count (`evaluation/metrics.py`); unitless ratio. | Lower | Evaluator WER uses tokenized case-insensitive NFC words. Empty references are denominator-protected. Dataset quality and normalization matter. |
| Canonical WER / canonical exact | `benchmark/stt.py` applies scoring-only equivalences for wake-name spelling, numbers and units, then computes WER/exact transcript. | Lower WER / higher exact | Not raw transcription fidelity; do not compare with raw WER without labeling. |
| Critical-terms exact | Ordered action/quantity/device term sequence equality (`benchmark/stt.py`). | Higher | Explicitly not full intent or exact-command accuracy; terms are extracted by a fixed regex. |
| Wake recall | Fraction of evaluated transcripts accepted as wake-bearing (`benchmark.stt.py`, E2E scorer). | Higher | Does not measure false-accept rate unless that is separately evaluated. |
| Latency p50/p95 | Interpolated percentiles of per-request elapsed milliseconds (`evaluation/metrics.py`, benchmark scripts). | Lower | Boundaries vary: model evaluator excludes one warm-up; STT per-clip inference excludes load/preprocessing; HTTP E2E excludes browser recording/VAD delay/playback. State the harness and boundary. |
| Valid-JSON latency | p50/p95 over rows with valid JSON only (`evaluation/metrics.py`). | Lower | Conditional subset may omit failures; always pair with validity and all-row latency. |
| STT latency / mean RTF | STT node p50 in ms in the evaluator; STT harness RTF is latency divided by audio duration (`benchmark/stt.py`). | Lower | RTF below 1 means faster than audio duration for that measured segment; it is not full interaction latency. |
| Decode tokens/s | Median server-reported predicted tokens/second (`evaluation/metrics.py`). | Higher throughput | Not a quality, safety or end-to-end speed metric; server field may be absent. |
| Sampled peak RSS | MiB sampled by `ResourceSampler` for Python/descendants and explicitly supplied server PID trees. | Lower, for equivalent workload | Sampled peak can miss spikes; shared pages may be double-counted. Server is excluded unless its PID is supplied. |
| Process CPU percent | Process CPU-seconds divided by elapsed wall time × 100 (`benchmark/performance.py`). | Context-dependent | 100% represents one fully occupied logical CPU, not whole-machine utilization. Lower is not automatically better if latency/work differs. |
| Errors / LLM calls | Counts captured per case or total attempts (`evaluation/metrics.py`, E2E summary). | Fewer errors; calls interpreted with task | Calls alone are not cost/token usage; retries and fast-router paths change counts. |
| STT load time | Model load milliseconds in STT harness output. | Lower startup time | Separate from resident-model inference latency; do not combine silently. |

Hardware manifests from `benchmark/performance.py` include platform, architecture, CPU counts, RAM, affinity and available cgroup limits. Resource sampler process scope and server PID list are stored with evaluation rows/manifests. CPU, RAM, cgroup and thermal state differ across Termux/Ubuntu proot, WSL and other machines; these environments are not interchangeable.

## Comparison and reporting checklist

- Keep dataset files, IDs, split, order and expected results fixed. Do not tune on holdout clips and then report them as untouched holdout.
- Record model ID/hash/revision, quantization, runtime, prompt/settings, thread/context configuration, hardware, OS/container, process limits, repeat count, warm-up treatment and measurement boundary.
- Preserve raw rows/manifests. Reports should link to exact run folders and identify historical baseline vs new measurement.
- Label calculations (absolute delta, relative change) separately from raw measurements. Do not say “improved” when datasets/configuration differ or uncertainty/sample size cannot support it.
- If a CLI or report does not expose a requested metric, mark it unavailable; do not infer or fabricate it.
