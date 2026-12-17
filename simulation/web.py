"""One local simulator shared by browser tabs; no physical hardware dispatch."""
import argparse
from contextlib import nullcontext
from io import BytesIO
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import tempfile
import wave
from threading import Lock, Thread
from time import monotonic, perf_counter
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from ai.camera import CAMERA_SECONDS, CameraSession, camera_command
from ai.conversation_memory import ConversationMemory
from ai.voice_gate import VoiceGate
from copy import deepcopy
from ai.prompt_builder import vision_requested
from ai.llama_client import LlamaClient
from ai.router import CocoRouter
from ai.tts_engine import synthesize
from ai.whisper_engine import stt_runtime, transcribe
from ai.yolo_engine import YoloDetector
from config.settings import ROOT, Settings, project_path
from simulation.mock_firmware import MockFirmware
from workflow.graph import build_graph


class Simulator:
    def __init__(self, settings, *, client=None, detector=None, speaker=synthesize, memory=None):
        self.settings = settings
        self.client = client or LlamaClient(settings)
        self.router = CocoRouter(settings, local_client=self.client)
        self.detector = detector if detector is not None else YoloDetector()
        self.firmware = MockFirmware()
        self.lock = Lock()
        self.speaker = speaker
        self.audio = ROOT / "output/ui"
        self.audio.mkdir(parents=True, exist_ok=True)
        self.camera = CameraSession(on_timeout=self.camera_timeout)
        self.memory = memory if memory is not None else ConversationMemory(
            ':memory:' if settings.memory_path == ':memory:' else project_path(settings.memory_path))
        self.graph = build_graph(self.router, settings, self.firmware, camera=self.camera, speaker=speaker, memory=self.memory)
        self.timeout_audio = {}
        self.observations = {}
        self.observation_lock = Lock()
        self.voice_gate = VoiceGate(seconds=CAMERA_SECONDS)
        self.jobs = {}
        self.jobs_lock = Lock()
        self.listen_lock = Lock()

    def camera_timeout(self, event):
        self.voice_gate.complete()
        # Camera expiration must never wait for LLM, STT or TTS.
        Thread(target=self.speak_timeout, args=(event,), daemon=True).start()

    def speak_timeout(self, event):
        try:
            name = uuid4().hex + ".wav"
            self.speaker(event["response"], str(self.audio / name), self.settings)
            self.timeout_audio[event["id"]] = name
        except Exception as error:
            self.timeout_audio[event["id"]] = {"error": str(error)}

    def camera_status(self):
        snapshot = self.camera.snapshot()
        for event in snapshot["events"]:
            value = self.timeout_audio.get(event["id"])
            if isinstance(value, str):
                event["audio_url"] = "/api/audio/" + value
        return snapshot

    def chat(self, text, observation_id=None, *, wake_authorized=False, progress=None, voice_input=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 1500:
            raise ValueError("Nhập câu lệnh từ 1 đến 1500 ký tự.")
        name = uuid4().hex + ".wav"
        start = perf_counter()
        state_input = {"transcript": text, "tts_output": str(self.audio / name), "wake_authorized": wake_authorized}
        captured_now = self.camera.snapshot()
        if captured_now["active"] and vision_requested(text):
            state_input["captured_camera"] = captured_now
        if observation_id:
            with self.observation_lock:
                captured = self.observations.pop(observation_id, None)
            if captured and monotonic() - captured[0] <= 90:
                state_input["captured_camera"] = captured[1]
        # Camera controls must work while another request is waiting on the LLM.
        with nullcontext() if camera_command(text) else self.lock:
            result = self.graph.invoke(state_input, config={"configurable": {"progress": progress}})
            state = self.firmware.snapshot()
        result["timings_ms"]["end_to_end"] = (perf_counter() - start) * 1000
        if voice_input:
            result['heard_transcript'] = voice_input['transcript']
            result['timings_ms'].update(stt=voice_input['stt_ms'],
                audio_prepare=voice_input.get('audio_prepare_ms',0))
            result['timings_ms']['audio_to_response'] = (perf_counter()-voice_input['started'])*1000
        result["device_state"] = state
        result["camera"] = self.camera_status()
        if result.get("audio_output"):
            result["audio_url"] = "/api/audio/" + name
        return result

    def submit(self, text, observation_id=None, *, wake_authorized=False, voice_input=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 1500:
            raise ValueError("Nhập câu lệnh từ 1 đến 1500 ký tự.")
        name = uuid4().hex
        with self.jobs_lock:
            if sum(job["status"] == "running" for job in self.jobs.values()) >= 2:
                raise ValueError("Coco đang xử lý yêu cầu trước, bạn đợi một chút nhé.")
            while len(self.jobs) >= 64:
                finished = next((k for k, v in self.jobs.items() if v["status"] != "running"), None)
                if finished is None:
                    break
                del self.jobs[finished]
            self.jobs[name] = {"id": name, "status": "running", "stage": "queued", "events": [], "started": perf_counter()}
        def progress(stage, status, details):
            with self.jobs_lock:
                job = self.jobs[name]
                job["stage"] = stage
                job["events"].append({"stage": stage, "status": status,
                    "elapsed_ms": (perf_counter() - job["started"]) * 1000, "details": details})
        def run():
            try:
                result = self.chat(text, observation_id, wake_authorized=wake_authorized,
                                   progress=progress, voice_input=voice_input)
                self.voice_gate.complete(keep_listening=self.camera.snapshot()["active"])
                with self.jobs_lock:
                    self.jobs[name].update(status="done", result=result)
            except Exception as error:
                self.voice_gate.complete()
                with self.jobs_lock:
                    self.jobs[name].update(status="error", error=str(error))
        Thread(target=run, daemon=True).start()
        return {"job_id": name}

    def job(self, name):
        with self.jobs_lock:
            if name not in self.jobs:
                raise KeyError("Unknown job")
            return deepcopy(self.jobs[name])

    def voice(self, body):
        if not self.listen_lock.acquire(blocking=False):
            raise ValueError("STT đang bận. Bạn đợi một chút nhé.")
        try:
            started=perf_counter()
            result = self.listen(body)
            decision = self.voice_gate.accept(result["transcript"])
            result.update(decision)
            if decision["accepted"]:
                voice_input={**result,'started':started}
                result.update(self.submit(decision["command"], result.get("observation_id"),
                                          wake_authorized=True,voice_input=voice_input))
            elif decision["wake_detected"]:
                name = uuid4().hex + ".wav"
                self.speaker(decision["response"], str(self.audio / name), self.settings)
                result["audio_url"] = "/api/audio/" + name
            return result
        finally:
            self.listen_lock.release()

    def frame(self, generation, body):
        snapshot = self.camera.snapshot()
        if not snapshot["active"] or generation != snapshot["generation"]:
            raise PermissionError("Camera đã tắt.")
        detections = self.detector.detect(body)
        if not self.camera.accept(generation, detections):
            raise PermissionError("Khung hình đến sau khi camera đã tắt.")
        return self.camera_status()

    def listen(self, body):
        prepared=perf_counter()
        captured = self.camera.snapshot()
        observation_id = uuid4().hex if captured["active"] else None
        with tempfile.TemporaryDirectory(prefix="coco-mic-") as directory:
            source, wav = Path(directory) / "recording", Path(directory) / "command.wav"
            try:
                with wave.open(BytesIO(body)) as audio:
                    normalized=(audio.getnchannels(),audio.getsampwidth(),audio.getframerate(),audio.getcomptype())==(1,2,16000,'NONE')
                    if not 0<audio.getnframes()/audio.getframerate()<=30:
                        raise ValueError('Expected audio between 0 and 30 seconds')
            except (wave.Error,EOFError):
                normalized=False
            if normalized:
                wav.write_bytes(body)
            else:
                source.write_bytes(body)
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source),
                                "-t", "30", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                               check=True, capture_output=True, timeout=40)
            start = perf_counter()
            text = transcribe(str(wav), self.settings)
            if observation_id:
                with self.observation_lock:
                    self.observations[observation_id] = (monotonic(), captured)
                    while len(self.observations) > 16:
                        self.observations.pop(next(iter(self.observations)))
            return {"transcript": text, "stt_ms": (perf_counter() - start) * 1000,
                    "audio_prepare_ms":(start-prepared)*1000,
                    "observation_id": observation_id}

    def close(self):
        self.camera.stop()
        self.router.close()
        self.memory.close()

    def select_inference_backend(self, backend):
        with self.lock:
            return self.router.select_backend(backend)


def make_server(simulator, port=7860):
    class Handler(BaseHTTPRequestHandler):
        timeout = 40

        def log_message(self, format, *args):
            if self.path != "/api/camera" and not self.path.startswith("/api/jobs/"):
                super().log_message(format, *args)

        def reply(self, data, status=200, content_type="application/json; charset=utf-8"):
            body = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, (dict, list)) else data
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                self.reply((ROOT / "simulation/index.html").read_bytes(), content_type="text/html; charset=utf-8")
            elif path == '/idle-sound.js':
                self.reply((ROOT/'simulation/idle_sound.js').read_bytes(),content_type='text/javascript; charset=utf-8')
            elif path == "/api/status":
                self.reply({"model": simulator.settings.model, "mode": "simulation",
                            "ai_backend": simulator.router.backend,
                            "cloud_available": simulator.router.cloud_configured,
                            "state": simulator.firmware.snapshot(), "camera": simulator.camera_status(),
                            "voice": simulator.voice_gate.status(), "stt": simulator.settings.whisper_model,
                            "stt_config":stt_runtime(simulator.settings),
                            "tts": simulator.settings.tts_backend, 'tts_style':simulator.settings.tts_style,
                            'memory':simulator.memory.snapshot(), "fast_router": simulator.settings.fast_router})
            elif path == '/api/memory':
                self.reply(simulator.memory.snapshot())
            elif path.startswith("/api/jobs/"):
                try:
                    self.reply(simulator.job(path.removeprefix("/api/jobs/")))
                except KeyError:
                    self.reply({"error": "Unknown job"}, 404)
            elif path == "/api/camera":
                self.reply(simulator.camera_status())
            elif path.startswith("/api/audio/"):
                name = path.removeprefix("/api/audio/")
                if len(name) == 36 and name.endswith(".wav") and all(c in "0123456789abcdef" for c in name[:-4]):
                    file = simulator.audio / name
                    if file.is_file():
                        self.reply(file.read_bytes(), content_type="audio/wav")
                        return
                self.reply({"error": "Audio not found"}, 404)
            else:
                self.reply({"error": "Not found"}, 404)

        def do_POST(self):
            parsed = urlparse(self.path)
            # Local browser only; never enable wildcard CORS or public binding.
            origin = self.headers.get("Origin")
            if origin and origin != f"http://{self.headers.get('Host')}":
                self.reply({"error": "Origin rejected"}, 403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                limit = 2_000_000 if parsed.path == "/api/frame" else 8_000_000
                if not 0 < size <= limit:
                    raise ValueError("Request body too large or empty")
                body = self.rfile.read(size)
                if parsed.path == "/api/chat":
                    payload = json.loads(body)
                    result = simulator.chat(payload["text"], payload.get("observation_id"))
                elif parsed.path == "/api/jobs":
                    payload = json.loads(body)
                    text = payload["text"]
                    decision = simulator.voice_gate.accept(text)
                    if decision.get("wake_detected") and not decision["accepted"]:
                        result = decision
                    else:
                        result = simulator.submit(decision.get("command", text), payload.get("observation_id"),
                                                  wake_authorized=decision["accepted"])
                elif parsed.path == "/api/voice":
                    result = simulator.voice(body)
                elif parsed.path == "/api/settings/ai-backend":
                    payload = json.loads(body)
                    selected = simulator.select_inference_backend(payload.get("backend"))
                    result = {"ai_backend": selected, "cloud_available": simulator.router.cloud_configured}
                elif parsed.path == "/api/transcribe":
                    result = simulator.listen(body)
                elif parsed.path == "/api/frame":
                    generation = int(parse_qs(parsed.query)["generation"][0])
                    result = simulator.frame(generation, body)
                elif parsed.path == "/api/camera/stop":
                    simulator.camera.stop()
                    result = simulator.camera_status()
                elif parsed.path == '/api/memory/clear':
                    with simulator.lock:
                        simulator.memory.clear()
                    result=simulator.memory.snapshot()
                else:
                    self.reply({"error": "Not found"}, 404)
                    return
                self.reply(result)
            except PermissionError as error:
                self.reply({"error": str(error)}, 403)
            except (ValueError, KeyError, TypeError) as error:
                self.reply({"error": str(error)}, 400)
            except Exception as error:
                self.reply({"error": f"{type(error).__name__}: {error}"}, 500)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args()
    simulator = Simulator(Settings.from_env())
    server = make_server(simulator, args.port)
    print(f"Coco simulator: http://localhost:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        simulator.close()


if __name__ == "__main__":
    main()
