---
{"name":"benchmark-evaluation","description":"Use when running, analyzing, comparing, or reporting Coco performance evaluations and benchmark runs. Do not load for ordinary code fixes or unit-test debugging."}
---

# Coco benchmark and evaluation workflow

Use this Skill for performance benchmark/evaluation tasks only; do not activate it for ordinary code changes or unit-test diagnosis. Read [project context](../../../project_context.md), then inspect only the relevant entry point, dataset, manifests and reports. Detailed metric definitions and output hazards are in [references/metrics-and-entrypoints.md](references/metrics-and-entrypoints.md).

## Choose the right evidence

- `tests/`: unit/integration correctness checks; not performance scores.
- `evaluation/`: fixed cases, scoring and model/workflow evaluation.
- `benchmark/` and `scripts/benchmark_*.py`: STT, model matrix, simulator and end-to-end measurement harnesses.
- `reports/`: dated human-readable results; `evaluation/results/` contains raw JSON/JSONL, manifests and other run artifacts. Treat both as evidence and preserve them.

Before any run:

1. Inspect the exact script and dataset, including warm-up, reset, repeat, output and process behavior.
2. Read prior report/manifests and confirm model/runtime, test hash, hardware, execution environment, configuration, repetitions and timing boundaries.
3. Check the output path and every file the script writes. Use a new, non-existing run directory where supported. Some scripts have fixed/default paths or write beside source results; see the reference.
4. Check whether the run calls a live simulator, clears memory, changes simulated state, starts model processes, consumes private audio, or writes to existing results.
5. Obtain explicit approval before an expensive/full benchmark, a run that changes live state, downloads/installs anything, or changes benchmark criteria/configuration.

Do not alter baseline cases, expected outputs, assertions, metric definitions or repetitions to produce better results. Do not delete or rewrite old reports/artifacts. Model-generated text is not a device ACK. Do not represent simulation as hardware evidence.

## Compare and report

Keep the same cases, split, repeats, warm-up policy, model/runtime revisions, prompt/configuration, hardware, process limits and measurement boundaries for a direct comparison. Record these from the manifest and actual run; do not infer missing conditions. If conditions differ, say the results are not directly comparable.

Separate measured values from historical baseline, calculated deltas, hypotheses and unverified assumptions. State sample count and limitations. Report failed/error cases and correctness/safety measures alongside latency and resource measures. Preserve raw outputs and cite the script, configuration and manifest that produced each claim. Never claim improvement unless equivalent-condition evidence supports it.

Do not start a full benchmark merely to diagnose a small issue; prefer the smallest relevant existing check. A task that only fixes application code should not load or run this Skill unless evaluation is specifically requested.
