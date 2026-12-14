# AGENTS.md

## Engineering principles

- Prefer the smallest correct change; inspect relevant code and documentation first.
- Preserve existing behavior and user changes. Do not invent implementation status.
- Separate implemented, simulated, intended, planned and hardware-verified behavior.
- Report discrepancies between code and documentation instead of resolving them by assumption.

## Safety and approval

Get explicit approval before changing command schemas, validation/dispatch rules, safety boundaries, hardware communication, firmware protocols or responsibilities, hardware pins, model/runtime selection, or benchmark criteria. Also get approval before provisioning cloud resources, accessing remote machines, uploading project data, or downloading models.

Never treat model output as an ACK; never connect model output directly to hardware. Preserve tests, expected results, benchmark cases and artifacts. Do not expose secrets, or commit, push, reset, clean or delete project files or artifacts.

Do not enable always-on camera processing or add unnecessary agentic loops without explicit approval. Never weaken tests/assertions, change expected outputs or reduce benchmark repetitions to improve apparent results; do not alter metrics or their definitions to create misleading improvements.

## Documentation discovery

Start with `project_context.md` for current state. Read `README.md` for setup and operation, `info.md` for intended hardware architecture, and `communication/README.md` for transport status only when relevant. Use [docs/architecture-map.md](docs/architecture-map.md) to locate code, then inspect the implementation and targeted tests. Read reports and benchmark manifests only for the experiment in question; do not scan the repository wholesale.

Treat dated reports as evidence for their snapshot, not proof of current state. Keep detailed procedures in their relevant documents and avoid duplicating them here.

## Implementation and verification

1. Understand the request and inspect affected code/configuration.
2. For complex or safety-sensitive work, identify scope and risks; wait for approval when required.
3. Make the smallest authorized change.
4. Run the smallest relevant checks, then broader checks when shared behavior is affected. Do not run full tests or benchmarks without a reason.
5. Inspect `git diff` and `git status`; report exactly what was checked and what remains unverified.

Use the environment-specific commands in `README.md`. On Galaxy Z Flip5 Termux, Python runs inside Ubuntu via `proot-distro`; never invoke `.venv-termux/bin/python` directly from native Termux. Keep simulated results separate from real-device measurements; preserve benchmark conditions and criteria.

## Communication

Use Vietnamese by default, with English for code and standard technical terms. Be concise, technically accurate, and explicit about uncertainty and verification.

@RTK.md

<!-- CODEGRAPH_START -->
## CodeGraph

For symbol, caller/callee, dependency and impact questions in an indexed project, use CodeGraph where helpful. Follow the architecture-map-first, exact-text `rg`, source-inspection and related-test guidance above; treat graph results as navigation and fall back to direct tools when stale or ambiguous.
<!-- CODEGRAPH_END -->
