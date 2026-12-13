import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

from config.settings import ROOT, Settings
from evaluation.evaluator import evaluate
from scripts.fetch_models import sha256_file


def wait_ready(process, port, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("llama-server exited during startup; inspect server.log")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            pass
        time.sleep(.5)
    raise TimeoutError("llama-server did not become ready")


def main():
    parser = argparse.ArgumentParser(description="Sequential CPU baseline, one resident model at a time")
    parser.add_argument("--models", nargs="+", default=["qwen25-3b", "qwen3-1.7b", "qwen3-4b"])
    parser.add_argument("--prompts", nargs="+", choices=["plain", "xml", "xml_examples", "vietnamese", "compact"], default=["xml"])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--workflow", action="store_true")
    parser.add_argument("--tts", action="store_true")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    specifications = json.loads((ROOT / "deploy/models.json").read_text())
    if args.repeats < 1 or set(args.models) - {name for name in specifications if name.startswith("qwen")}:
        parser.error("Invalid model IDs or repeat count")
    # Fail before downloading/loading anything, and never benchmark an unrelated existing server.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", args.port))
    model_paths = {}
    for name in args.models:
        spec = specifications[name]
        path = ROOT / spec["destination"]
        if not path.is_file() or path.stat().st_size != spec["size"] or sha256_file(path) != spec["sha256"]:
            raise ValueError(f"Missing/unverified {name}; run scripts/fetch_models.py")
        model_paths[name] = path
    directory = args.output or ROOT / "evaluation/results" / ("matrix-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True, exist_ok=False)
    settings = Settings.from_env()
    comparisons = []
    for name in args.models:
        model_dir = directory / name
        model_dir.mkdir()
        command = [sys.executable, str(ROOT / "scripts/serve_llm.py"), str(model_paths[name]),
                   "--threads", str(args.threads), "--context", str(args.context), "--port", str(args.port),
                   "--alias", name]
        with (model_dir / "server.log").open("w") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
            try:
                wait_ready(process, args.port)
                for variant in args.prompts:
                    selected = replace(settings, model=name, prompt_variant=variant,
                                       base_url=f"http://127.0.0.1:{args.port}/v1", retries=0)
                    result_dir, summary = evaluate(selected, repeats=args.repeats, cases_path=args.cases,
                                                    output_dir=model_dir / variant, server_pids=[process.pid],
                                                    workflow=args.workflow, tts=args.tts)
                    metadata = {"server_command": command, "model": specifications[name],
                                "threads": args.threads, "context": args.context,
                                "backend": "cpu", "gpu_layers": 0}
                    (result_dir / "server-config.json").write_text(json.dumps(metadata, indent=2))
                    comparisons.append({"model": name, "prompt": variant, **summary})
                    (directory / "comparison.json").write_text(json.dumps(comparisons, indent=2))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    print(f"Benchmark complete: {directory}")


if __name__ == "__main__":
    main()
