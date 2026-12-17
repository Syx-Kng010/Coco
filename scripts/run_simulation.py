#!/usr/bin/env python3
"""Start the selected model and simulator together; Ctrl-C stops both."""
import os
import argparse
from dataclasses import replace
from pathlib import Path
import signal
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmark.run_matrix import wait_ready
from config.settings import Settings
from scripts.fetch_models import sha256_file
from simulation.web import Simulator, make_server
import json


def main():
    os.chdir(ROOT)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stt-threads',type=int,help='Override STT CPU threads; capped by CPU affinity')
    args=parser.parse_args()
    settings = Settings.from_env()
    if args.stt_threads is not None:
        settings=replace(settings,whisper_threads=args.stt_threads)
    from ai.router import CocoRouter
    cloud_probe = CocoRouter(settings)
    cloud_primary = cloud_probe.cloud_configured and cloud_probe.cloud_healthy()
    cloud_probe.close()
    specs = json.loads((ROOT / "deploy/models.json").read_text())
    if settings.model not in specs or not settings.model.startswith("qwen"):
        raise ValueError("Set LLAMA_MODEL to a pinned Qwen model ID in .env")
    stt_id = next((name for name, spec in specs.items() if spec["destination"] == settings.whisper_model or spec["destination"] == settings.whisper_model + "/model.bin"), None)
    if not stt_id:
        raise ValueError("WHISPER_MODEL must point to a pinned artifact")
    required = [settings.model, stt_id, "yolov8n"]
    if settings.stt_backend == "faster_whisper":
        required.extend(name for name, spec in specs.items() if spec["destination"].startswith(settings.whisper_model + "/"))
    if settings.tts_backend == "piper":
        required.extend(["piper-vi", "piper-vi-config"])
    for name in required:
        spec = specs[name]
        model = ROOT / spec["destination"]
        if not model.is_file() or model.stat().st_size != spec["size"] or sha256_file(model) != spec["sha256"]:
            raise ValueError(f"Missing/unverified model {name}; run scripts/fetch_models.py")
    (ROOT / "logs").mkdir(exist_ok=True)
    server = realtime = simulator = stt_process = None
    for port in (8080, 7860, 7861, 8178):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))
    with (ROOT / "logs/simulation-llama.log").open("a") as log:
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts/serve_llm.py"),
                                    str(ROOT / specs[settings.model]["destination"]), "--alias", settings.model],
                                   stdout=log, stderr=subprocess.STDOUT)
        def shutdown(signum, frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, shutdown)
        try:
            wait_ready(process, 8080)
            if settings.stt_backend == "faster_whisper" and not cloud_primary:
                from ai.whisper_engine import load_stt,stt_runtime
                load_stt(settings)
                print('STT:',json.dumps(stt_runtime(settings),ensure_ascii=False),flush=True)
            if settings.whisper_url and settings.stt_backend == "whisper.cpp":
                stt_log = (ROOT / "logs/simulation-whisper.log").open("a")
                stt_process = subprocess.Popen([str(ROOT / ".runtime/whisper.cpp/build/bin/whisper-server"),
                    "-m", str(ROOT / settings.whisper_model), "-t", str(settings.whisper_threads),
                    "-ng", "-l", "vi", "-nf", "-bs", "1", "-bo", "1", "--host", "127.0.0.1", "--port", "8178"],
                    stdout=stt_log, stderr=subprocess.STDOUT)
                wait_ready(stt_process, 8178)
                stt_log.close()
            simulator = Simulator(settings)
            if settings.tts_backend == "piper" and (not cloud_primary or not settings.cloud_tts_configured):
                from ai.tts_engine import piper_audio
                piper_audio("Coco tat cam day", str(ROOT / settings.tts_model), settings.tts_style)
                piper_audio("Coco đang nghe. Bạn nói lệnh nhé.", str(ROOT / settings.tts_model), settings.tts_style)
                piper_audio("Đã thực hiện yêu cầu trong mô phỏng.", str(ROOT / settings.tts_model), settings.tts_style)
                if cloud_primary:
                    piper_audio("Roro dang san sang", str(ROOT / settings.tts_model), 'cartoon')
            server = make_server(simulator, 7860)
            from simulation.realtime import RealtimeServer
            realtime = RealtimeServer(simulator, 7860, 7861).start()
            simulator.websocket_port = realtime.port
            print(f"Coco ({settings.model}): http://localhost:7860", flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if server:
                server.server_close()
            if realtime:
                realtime.close()
            if simulator:
                simulator.close()
            if stt_process:
                stt_process.terminate()
                try:
                    stt_process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    stt_process.kill()
                    stt_process.wait()
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
