import json
from threading import Thread
import urllib.error
import urllib.request

import pytest

from ai.camera import CAMERA_SECONDS, CAMERA_TIMEOUT_MESSAGE, CameraSession, camera_command
from config.settings import Settings
from simulation.web import Simulator, make_server
from tests.test_workflow import FakeClient
from workflow.graph import build_graph


@pytest.mark.parametrize("text", ["Coco nhìn nè", "đừng bật camera", "nếu bật camera thì sao", "bật camera rồi đi tới", "camera", "hãy giải thích bật camera"])
def test_only_explicit_command_opens_camera(text):
    assert camera_command(text) is None


def test_explicit_camera_lifecycle_has_no_llm_and_expires_without_question(tmp_path):
    now, notifications = [100.], []
    camera = CameraSession(clock=lambda: now[0], schedule=False, on_timeout=notifications.append)
    client = FakeClient()
    graph = build_graph(client, Settings(), camera=camera)
    result = graph.invoke({"transcript": "Coco bật camera"})
    assert result["camera"]["active"] and result["attempts"] == 0
    assert not client.calls
    generation = camera.generation
    now[0] += 9
    graph.invoke({"transcript": "coco bat camera"})
    assert camera.deadline == 100 + CAMERA_SECONDS  # no extension on repeat
    assert camera.accept(generation, [{"label": "cốc"}])
    now[0] = 100 + CAMERA_SECONDS
    snapshot = camera.snapshot()
    assert not snapshot["active"] and not snapshot["detections"]
    assert notifications[0]["response"] == CAMERA_TIMEOUT_MESSAGE
    camera.snapshot()
    assert len(notifications) == 1
    assert not camera.accept(generation, [{"label": "old frame"}])
    graph.invoke({"transcript": "cô cô bật camera"})
    assert not camera.accept(generation, [{"label": "previous session"}])


def test_look_cannot_read_detections_when_camera_off(tmp_path):
    response = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "Hãy bật camera."}
    client = FakeClient(response)
    result = build_graph(client, Settings()).invoke({"transcript": "Coco nhìn nè", "detections_path": str(tmp_path / "missing")})
    assert not result["error"]
    assert client.calls[0][1]["detections"] == []
    assert client.calls[0][1]["camera"]["active"] is False


def test_web_camera_rejects_frames_before_activation_and_after_timeout(tmp_path):
    class Detector:
        calls = 0
        def detect(self, body):
            self.calls += 1
            return [{"label": "cốc", "confidence": .9, "bbox": [0., 0., 1., 1.]}]
    def speaker(text, destination, settings):
        return destination
    detector = Detector()
    app = Simulator(Settings(memory_path=':memory:'), client=FakeClient(), detector=detector, speaker=speaker)
    now = [1.]
    app.camera = CameraSession(clock=lambda: now[0], schedule=False)
    app.graph = build_graph(app.client, Settings(), app.firmware, camera=app.camera, speaker=speaker)
    server = make_server(app, 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    def post(path, body):
        return json.load(urllib.request.urlopen(urllib.request.Request(base + path, data=body)))
    try:
        with pytest.raises(urllib.error.HTTPError) as blocked:
            post("/api/frame?generation=0", b"frame")
        assert blocked.value.code == 403 and detector.calls == 0
        result = post("/api/chat", json.dumps({"text": "cô cô bật camera"}).encode())
        generation = result["camera"]["generation"]
        assert post(f"/api/frame?generation={generation}", b"frame")["detections"]
        now[0] += CAMERA_SECONDS
        with pytest.raises(urllib.error.HTTPError):
            post(f"/api/frame?generation={generation}", b"frame")
        assert detector.calls == 1
    finally:
        server.shutdown()
        server.server_close()
        app.close()


def test_timer_expires_without_polling():
    from threading import Event
    event = Event()
    now = [100.]
    camera = CameraSession(clock=lambda: now[0], schedule=False, on_timeout=lambda _: event.set())
    camera.start()
    now[0] += CAMERA_SECONDS
    camera._timeout(camera.generation)
    assert event.is_set()
    assert camera.deadline == 0


def test_audio_question_keeps_observation_captured_before_stt_timeout():
    response = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "Có cốc."}
    client = FakeClient(response)
    camera = CameraSession(schedule=False)
    captured = {"active": True, "remaining_ms": 1000, "detections": [{"label": "cốc"}]}
    graph = build_graph(client, Settings(), camera=camera)
    result = graph.invoke({"transcript": "Coco nhìn xem vật gì?", "captured_camera": captured})
    assert not camera.snapshot()["active"]
    assert client.calls[0][1]["detections"] == captured["detections"]
    assert result["context"]["camera"]["captured_before_stt"]


def test_vision_uses_detector_labels_and_never_dispatches_hallucinated_movement():
    from simulation.mock_firmware import MockFirmware
    from tests.test_safety import output
    camera, firmware = CameraSession(schedule=False), MockFirmware()
    camera.start()
    camera.accept(camera.generation, [{"label": "cốc"}])
    client = FakeClient(output("forward"))
    result = build_graph(client, Settings(), firmware, camera=camera).invoke({"transcript": "Coco nhìn vật gì?"})
    assert not firmware.history
    assert result["final_output"]["commands"] == []
    assert result["final_response"] == "Coco thấy: cốc."
    assert len(client.calls) == 1


def test_capture_closes_before_model_inference_and_keeps_evidence():
    camera = CameraSession(schedule=False)
    camera.start()
    camera.accept(camera.generation, [{"label": "cốc"}])
    class Client(FakeClient):
        def generate(self, text, context):
            assert not camera.snapshot()["active"]
            assert context["detections"] == [{"label": "cốc"}]
            return super().generate(text, context)
    client = Client({"schema_version":"1.1","intent":"conversation","commands":[],"response":"Có cốc."})
    result = build_graph(client, Settings(), camera=camera).invoke({"transcript":"Đây là vật gì?"})
    assert result["final_response"] == "Coco thấy: cốc."
