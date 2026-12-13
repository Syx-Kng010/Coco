import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from ai.llama_client import LlamaClient
from ai.conversation_memory import ConversationMemory
from ai.whisper_engine import stt_runtime
from benchmark.performance import ResourceSampler
from config.settings import Settings, project_path
from workflow.graph import build_graph


def main():
    parser = argparse.ArgumentParser(description="Coco offline simulation; stdout is one schema-valid JSON")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--text")
    inputs.add_argument("--audio", help="Prerecorded mono 16 kHz PCM16 WAV")
    parser.add_argument("--detections", help="Normalized YOLO JSON, read only on an explicit vision request")
    parser.add_argument("--tts", help="Write offline Vietnamese TTS to a WAV file")
    parser.add_argument("--play", action="store_true", help="Play the generated WAV on this machine")
    parser.add_argument("--server-pid", type=int, action="append", default=[])
    parser.add_argument("--report", help="Save timings/state separately from the output contract")
    args = parser.parse_args()
    if args.play and not args.tts:
        parser.error("--play requires --tts")
    settings = Settings.from_env()
    client = LlamaClient(settings)
    memory = ConversationMemory(':memory:' if settings.memory_path == ':memory:' else project_path(settings.memory_path))
    graph = build_graph(client, settings, memory=memory)
    state = {"audio_path": args.audio, "transcript": args.text or "",
             "detections_path": args.detections, "tts_output": args.tts}
    start = perf_counter()
    try:
        with ResourceSampler(args.server_pid) as resources:
            result = graph.invoke(state)
    finally:
        client.close()
        memory.close()
    result["timings_ms"]["end_to_end"] = (perf_counter() - start) * 1000
    result["resources"] = resources.report()
    if args.audio:
        result['stt_config']=stt_runtime(settings)
    print(json.dumps(result["final_output"], ensure_ascii=False))
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.play and result.get("audio_output"):
        subprocess.run(["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", result["audio_output"]], check=True)
    if result.get("error"):
        print(result["error"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
