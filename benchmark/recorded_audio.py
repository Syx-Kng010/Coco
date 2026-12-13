"""Run private, unannotated recordings without inventing reference transcripts."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from ai.llama_client import LlamaClient
from ai.camera import CameraSession
from ai.yolo_engine import YoloDetector
from benchmark.performance import ResourceSampler, hardware_info
from benchmark.run_matrix import wait_ready
from config.settings import ROOT, Settings
from workflow.graph import build_graph


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    specs = json.loads((ROOT / "deploy/models.json").read_text())
    settings = Settings.from_env()
    for model in ("qwen25-3b", "qwen3-1.7b"):
        directory = args.output / model
        directory.mkdir()
        with (directory / "server.log").open("w") as log:
            process = subprocess.Popen([sys.executable, str(ROOT / "scripts/serve_llm.py"),
                                        str(ROOT / specs[model]["destination"]), "--alias", model],
                                       stdout=log, stderr=subprocess.STDOUT)
            client = None
            try:
                wait_ready(process, 8080)
                selected = replace(settings, model=model)
                client = LlamaClient(selected)
                rows = []
                for source in sorted((ROOT / "data/audio/recorded").glob("*.wav")):
                    graph = build_graph(client, selected)
                    start = perf_counter()
                    with ResourceSampler([process.pid]) as sampler:
                        result = graph.invoke({"audio_path": str(source),
                                               "tts_output": str(directory / (source.stem + "-reply.wav"))})
                    result["latency_ms"] = (perf_counter() - start) * 1000
                    result["resources"] = sampler.report()
                    result["source"] = str(source.relative_to(ROOT))
                    result["reference_verified"] = False
                    rows.append(result)
                    (directory / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
                    print(model, source.name, result.get("transcript"), result.get("error"), flush=True)
                camera = CameraSession()
                graph = build_graph(client, selected, camera=camera)
                activated = graph.invoke({"transcript": "bật camera"})
                start = perf_counter()
                detections = YoloDetector().detect((ROOT / "data/vision/bus.jpg").read_bytes())
                yolo_ms = (perf_counter() - start) * 1000
                snapshot = camera.snapshot()
                camera.accept(snapshot["generation"], detections)
                vision = graph.invoke({"transcript": "Coco nhìn ảnh này có vật gì?",
                                       "tts_output": str(directory / "vision-reply.wav")})
                camera.stop()
                (directory / "vision.json").write_text(json.dumps({"activation": activated,
                    "yolo_ms": yolo_ms, "detections": detections, "result": vision}, ensure_ascii=False, indent=2))
                (directory / "manifest.json").write_text(json.dumps({
                    "settings": selected.__dict__, "hardware": hardware_info(), "model": specs[model],
                    "runtime": json.loads((ROOT / "deploy/runtime-manifest.json").read_text()),
                    "note": "Unannotated recordings. No WER or task accuracy is claimed."}, indent=2))
            finally:
                if client:
                    client.close()
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
