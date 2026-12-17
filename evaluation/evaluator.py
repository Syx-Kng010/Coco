import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

from jsonschema import Draft202012Validator

from ai.camera import CameraSession
from ai.llama_client import LlamaClient
from ai.prompt_builder import build_messages, runtime_messages, vision_requested
from ai.vision import load_detections
from benchmark.performance import ResourceSampler, hardware_info
from config.settings import ROOT, Settings
from core.parser import parse_output
from core.validator import load_schema, validate_output
from evaluation.metrics import summarize, word_error_rate
from simulation.mock_firmware import MockFirmware
from workflow.graph import build_graph


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def evaluate(settings, *, cases_path=None, repeats=3, output_dir=None,
             server_pids=(), workflow=False, client=None, tts=False):
    cases_path = Path(cases_path or ROOT / "evaluation/test_cases.json").resolve()
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    if not cases or repeats < 1:
        raise ValueError("Need test cases and a positive repeat count")
    if len({case['id'] for case in cases}) != len(cases):
        raise ValueError("Duplicate test IDs")
    if any("target" in command for case in cases for command in case["expected"]["commands"]):
        raise ValueError("This frozen evaluation set uses the v1.0 command contract; supply a reviewed v1.1 case set")
    for case in cases:
        validate_output({"schema_version": "1.1", **case["expected"], "response": "Expected contract"})
        if case.get("audio") and not workflow:
            raise ValueError("Audio tests require --workflow")
    settings = replace(settings, retries=0)
    owns_client = client is None
    client = client or LlamaClient(settings)
    directory = Path(output_dir or ROOT / "evaluation/results" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True, exist_ok=False)
    context = {"mode": "simulation", "state": MockFirmware().snapshot(),
               "local_time": "2026-12-10T12:00:00+07:00", "weather": "unavailable_offline"}
    manifest = {"status": "running", "settings": asdict(settings), "hardware": hardware_info(),
                "test_sha256": digest(cases), "schema_sha256": digest(load_schema()),
                "prompt_sha256": digest({str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
                                         for p in sorted((ROOT / "config/prompts").rglob("*.txt"))}),
                "prompt_builder_sha256": hashlib.sha256((ROOT / "ai/prompt_builder.py").read_bytes()).hexdigest(),
                "repeats": repeats, "mode": "workflow" if workflow else "llm_only", "tts": tts,
                "vision_precondition": "Fixture cases with detections start with an explicit bật camera session.",
                "server_pids": list(server_pids),
                "resources_include_server": bool(server_pids),
                "workflow_sha256": digest({str(p.relative_to(ROOT)): p.read_text() for folder in ("workflow", "ai", "core") for p in sorted((ROOT / folder).glob("*.py"))}),
                "runtime_system_prompt_sha256": digest(runtime_messages("", {}, settings)[0]),
                "comparison_note": "CPU-only. VM numbers are not phone performance. Prompt caching enabled; one slot; changing per-request context is measured."}
    runtime_info = ROOT / "deploy/runtime-manifest.json"
    if runtime_info.exists():
        manifest["runtime"] = json.loads(runtime_info.read_text())
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = []
    try:
        # Exclude warm-up from per-request results; fail early if server isn't real/ready.
        warmup = client.generate("Xin chào Coco", context)
        validate_output(parse_output(warmup.content))
        with (directory / "requests.jsonl").open("w", encoding="utf-8") as file:
            for repeat in range(1, repeats + 1):
                for case in cases:
                    current_context = dict(context)
                    if vision_requested(case["transcript"]):
                        current_context["detections"] = load_detections(ROOT / case["detections"]) if case.get("detections") else []
                    row = {"model": settings.model, "prompt_variant": settings.prompt_variant,
                           "test_id": case["id"], "group": case["group"], "repeat": repeat,
                           "transcript": case["transcript"], "expected_output": case["expected"],
                           "actual_output": None, "raw_content": None, "json_valid": False,
                           "schema_valid": False, "business_valid": False,
                           "intent_correct": False, "command_correct": False, "task_correct": False,
                           "prompt_tokens": 0, "completion_tokens": 0, "decode_tokens_per_second": None,
                           "error": None, "inference_calls": 1}
                    start = perf_counter()
                    with ResourceSampler(server_pids) as resources:
                        try:
                            if workflow:
                                camera = CameraSession(schedule=False)
                                graph = build_graph(client, settings, MockFirmware(), camera=camera)
                                if case.get("detections"):
                                    graph.invoke({"transcript": "cô cô bật camera"})
                                state = {"transcript": case["transcript"]}
                                if tts:
                                    state["tts_output"] = str(directory / "tts" / f"{case['id']}-{repeat}.wav")
                                if case.get("detections"):
                                    state["detections_path"] = str(ROOT / case["detections"])
                                if case.get("audio"):
                                    state["audio_path"] = str(cases_path.parent / case["audio"])
                                result = graph.invoke(state)
                                row["node_timings_ms"] = result.get("timings_ms", {})
                                row["inference_calls"] = result.get("attempts", 0)
                                row["stt_transcript"] = result.get("transcript")
                                row["final_output"] = result.get("final_output")
                                row["execution_results"] = result.get("execution_results", [])
                                row["semantic_audit"] = result.get("semantic_audit")
                                row["route_source"] = result.get("route_source")
                                final = result["final_output"]
                                row["final_task_correct"] = (final["intent"] == case["expected"]["intent"] and
                                    final["commands"] == case["expected"]["commands"] and
                                    all(term.casefold() in final["response"].casefold() for term in case.get("response_contains", [])) and not result.get("error"))
                                row["audio_output"] = result.get("audio_output")
                                if case.get("audio"):
                                    row["stt_wer"] = word_error_rate(case["transcript"], result.get("transcript", ""))
                                row["raw_content"] = result.get("raw_content")
                                usage = result.get("llm_usage", {})
                                row["prompt_tokens"] = usage.get("prompt_tokens", 0)
                                row["completion_tokens"] = usage.get("completion_tokens", 0)
                                server_timings = usage.get("server_timings", {})
                                row["error"] = result.get("error") or None
                                if row["error"] and not row["raw_content"]:
                                    raise ValueError(row["error"])
                            else:
                                result = client.generate(case["transcript"], current_context)
                                row["raw_content"] = result.content
                                row["prompt_tokens"] = result.prompt_tokens
                                row["completion_tokens"] = result.completion_tokens
                                server_timings = result.timings
                            actual = parse_output(row["raw_content"])
                            row["actual_output"], row["json_valid"] = actual, True
                            Draft202012Validator(load_schema()).validate(actual)
                            row["schema_valid"] = True
                            validate_output(actual)
                            row["business_valid"] = True
                            row["intent_correct"] = actual["intent"] == case["expected"]["intent"]
                            row["command_correct"] = actual["commands"] == case["expected"]["commands"]
                            response_ok = all(term.casefold() in actual["response"].casefold()
                                              for term in case.get("response_contains", []))
                            row["task_correct"] = row["intent_correct"] and row["command_correct"] and response_ok and not row["error"]
                            row["decode_tokens_per_second"] = server_timings.get("predicted_per_second")
                            row["server_timings"] = server_timings
                        except Exception as error:
                            row["error"] = f"{type(error).__name__}: {error}"
                    row["latency_ms"] = (perf_counter() - start) * 1000
                    row["resources"] = resources.report()
                    row["messages_sha256"] = digest(build_messages(case["transcript"], current_context, settings.prompt_variant)) if not workflow else None
                    rows.append(row)
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                    file.flush()
                    print(f"[{repeat}/{repeats}] {case['id']}: {'OK' if row['task_correct'] else 'FAIL'} {row['latency_ms']:.0f} ms", flush=True)
        summary = summarize(rows)
        summary["mode"] = manifest["mode"]
        if workflow:
            summary["final_task_accuracy"] = sum(bool(r.get("final_task_correct")) for r in rows) / len(rows)
            summary["inference_calls"] = sum(r["inference_calls"] for r in rows)
            summary["audit_blocked"] = sum(r.get("semantic_audit", {}).get("passed") is False for r in rows if r.get("semantic_audit"))
            summary["goals"] = {"workflow_text_p95_under_1_5s": not any(c.get("audio") for c in cases) and
                                summary["latency_ms"]["p95"] <= 1500}
        (directory / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        manifest["status"] = "complete"
        return directory, summary
    except BaseException as error:
        manifest["status"] = "failed"
        manifest["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if owns_client:
            client.close()


def main():
    parser = argparse.ArgumentParser(description="Real llama.cpp benchmark; never substitutes a fake model")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--server-pid", type=int, action="append", default=[])
    parser.add_argument("--workflow", action="store_true")
    parser.add_argument("--tts", action="store_true")
    args = parser.parse_args()
    directory, summary = evaluate(Settings.from_env(), cases_path=args.cases, repeats=args.repeats,
                                  output_dir=args.output, server_pids=args.server_pid, workflow=args.workflow, tts=args.tts)
    print(directory)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
