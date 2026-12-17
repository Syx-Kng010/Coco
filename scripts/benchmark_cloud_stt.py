#!/usr/bin/env python3
"""Compare configured cloud Whisper models on the fixed voice_new set.

Only aggregate metrics and audio hashes are written; transcripts and credentials
are deliberately not persisted.
"""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import time
from time import perf_counter
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.cloud_media import transcribe_cloud
from benchmark.stt import canonical, critical_terms, load_cases
from config.settings import Settings
from evaluation.metrics import percentile, word_error_rate


def evaluate(model, cases, settings, min_interval, state):
    rows = []
    configured = replace(settings, cloud_stt_model=model)
    for case in cases:
        case_start = None
        error_type = None
        for attempt in range(2):
            wait = min_interval - (perf_counter() - state["last_request"])
            if state["last_request"] and wait > 0:
                time.sleep(wait)
            if case_start is None:
                case_start = perf_counter()
            state["last_request"] = perf_counter()
            try:
                transcript = transcribe_cloud(case["source"], configured)
                error_type = None
                break
            except Exception as error:
                status_code = getattr(getattr(error, "response", None), "status_code", None)
                error_type = f"{type(error).__name__}:{status_code}" if status_code else type(error).__name__
                if status_code == 429:
                    headers = getattr(getattr(error, "response", None), "headers", {})
                    try:
                        time.sleep(max(min_interval, float(headers.get("retry-after", min_interval))))
                    except (TypeError, ValueError):
                        time.sleep(min_interval)
        else:
            transcript = ""
        latency = (perf_counter() - case_start) * 1000
        reference = case["reference"]
        rows.append({
            "error_type": error_type,
            "latency_ms": latency,
            "raw_wer": word_error_rate(reference, transcript),
            "canonical_wer": word_error_rate(canonical(reference), canonical(transcript)),
            "canonical_exact": canonical(reference) == canonical(transcript),
            "critical_terms_exact": critical_terms(reference) == critical_terms(transcript),
            "wake_detected": any(term in canonical(transcript) for term in ("coco", "roro")),
        })
        print(f"{model}: clip {case['id']} {'error' if error_type else 'done'}", flush=True)
    return {
        "count": len(rows),
        "errors": sum(bool(row["error_type"]) for row in rows),
        "errors_by_type": {name: sum(row["error_type"] == name for row in rows)
                           for name in sorted({row["error_type"] for row in rows if row["error_type"]})},
        "raw_wer_weighted": sum(row["raw_wer"] * len(case["reference"].split())
                                 for row, case in zip(rows, cases)) /
                            max(1, sum(len(case["reference"].split()) for case in cases)),
        "canonical_mean_wer": sum(row["canonical_wer"] for row in rows) / len(rows),
        "canonical_exact": sum(row["canonical_exact"] for row in rows) / len(rows),
        "critical_terms_exact": sum(row["critical_terms_exact"] for row in rows) / len(rows),
        "wake_recall": sum(row["wake_detected"] for row in rows) / len(rows),
        "latency_ms_p50": percentile([row["latency_ms"] for row in rows], .5),
        "latency_ms_p95": percentile([row["latency_ms"] for row in rows], .95),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=["whisper-large-v3", "whisper-large-v3-turbo"])
    parser.add_argument("--data", type=Path, default=ROOT / "voice_new")
    parser.add_argument("--ids", nargs="+", type=int, help="Optional numbered clip subset")
    parser.add_argument("--min-interval", type=float, default=6.5,
                        help="Minimum seconds between requests (default: 6.5, below 10 RPM)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.min_interval < 0:
        parser.error("--min-interval must not be negative")
    settings = Settings.from_env()
    if not settings.cloud_stt_configured:
        parser.error("Cloud STT URL/key are not configured")
    if args.output.exists():
        parser.error("Output directory already exists")
    cases = load_cases(args.data)
    if args.ids:
        selected = set(args.ids)
        cases = [case for case in cases if case["id"] in selected]
        if len(cases) != len(selected):
            parser.error("Unknown clip ID in --ids")
    args.output.mkdir(parents=True)
    state = {"last_request": 0.0}
    summary = {model: evaluate(model, cases, settings, args.min_interval, state) for model in args.models}
    manifest = {
        "provider_host": urlsplit(settings.cloud_stt_url).hostname,
        "case_count": len(cases),
        "case_ids": [case["id"] for case in cases],
        "case_audio_sha256": {str(case["id"]): case["sha256"] for case in cases},
        "models": args.models,
        "language": "vi",
        "prompt": "configured Whisper domain prompt",
        "repeats": 1,
        "minimum_request_interval_seconds": args.min_interval,
        "raw_transcripts_saved": False,
        "note": "Same annotated recordings and prompt for every model; sequential requests, throttled to the configured minimum interval and one retry after errors. Per-clip latency excludes the scheduled wait before its first request but includes retry delay."
    }
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    (args.output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
