import json
from threading import Thread
import urllib.request

import httpx
import pytest

from ai.cloud_client import CloudBackendClient
from ai.llama_client import InferenceError, LLMResult
from ai.router import CocoRouter
from config.settings import Settings
from core.validator import validate_output
from simulation.mock_firmware import MockFirmware
from simulation.web import Simulator, make_server
from tests.test_safety import output
from workflow.graph import build_graph
from ai.prompt_builder import runtime_messages


def cloud_settings(**overrides):
    return Settings(cloud_backend_url="https://worker.example/v1/ai/fallback",
                    cloud_device_id="coco-test", cloud_device_token="device-secret",
                    cloud_stt_key="stt-test", cloud_yolo_url="https://vision.example/predict",
                    cloud_yolo_key="vision-test", cloud_tts_key="tts-test",
                    **overrides)


def test_cloud_client_uses_worker_contract_and_returns_candidate_without_dispatch():
    requests = []

    def respond(request):
        requests.append(request)
        body = json.loads(request.content)
        return httpx.Response(200, json={
            "request_id": body["request_id"], "status": "ok", "provider": "groq",
            "model": "configured-model", "structured_output": output("open", intent="smart_home_control", device="door_servo"),
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        client = CloudBackendClient(cloud_settings(), http_client=http)
        result = client.generate("Mở cửa", {
            "state": {"smart_home": {"door_servo": {"state": "closed"}}, "sensors": {"light_sensor": {"value": None, "status": "unavailable"}}},
            "safety": {"door_servo_angle_limits": (10, 90), "water_level_safe": None,
                       "water_pump_max_runtime_seconds": None},
            "local_time": "2026-12-17T12:00:00+07:00", "weather": "unavailable_offline",
            "camera": {"active": True, "remaining_ms": 2000, "captured_before_stt": True},
            "detections": [{"label": "cup", "confidence": 0.9, "bbox": [0.1, 0.2, 0.8, 0.9]}],
            "conversation": {"facts": {"user_name": "An", "internal": "omit"},
                             "recent_turns": [{"user": "Chào", "assistant": "Chào An."}]},
            "remembered": {"secret": "omit"},
        })

    sent = json.loads(requests[0].content)
    assert requests[0].url == "https://worker.example/v1/ai/fallback"
    assert requests[0].headers["authorization"] == "Bearer device-secret"
    assert sent["schema_version"] == "1.1"
    assert sent["context"]["safety"]["door_servo_angle_limits"] == {"min": 10, "max": 90}
    assert sent["context"]["conversation"]["facts"] == {"user_name": "An"}
    assert sent["context"]["camera"]["captured_before_stt"] is True
    assert sent["context"]["detections"][0]["label"] == "cup"
    assert sent["context"]["local_time"] == "2026-12-17T12:00:00+07:00"
    assert "remembered" not in sent["context"]
    assert result.provider == "groq" and result.model == "configured-model"
    assert json.loads(result.content)["schema_version"] == "1.1"
    assert "device-secret" not in repr(cloud_settings())


@pytest.mark.parametrize(("status", "message"), [
    (429, "quota"), (503, "không khả dụng"), (401, "provider_error"),
])
def test_cloud_client_maps_backend_http_errors(status, message):
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, json={"error_code": "provider_error"}))) as http:
        with pytest.raises(InferenceError, match=message):
            CloudBackendClient(cloud_settings(), http_client=http).generate("Xin chào", {})


def test_cloud_client_rejects_malformed_envelope_and_request_id_mismatch():
    def respond(request):
        return httpx.Response(200, json={"request_id": "wrong", "status": "ok", "provider": "groq",
                                         "model": "m", "structured_output": {}})
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        with pytest.raises(InferenceError, match="request_id"):
            CloudBackendClient(cloud_settings(), http_client=http).generate("Xin chào", {})


def test_coco_router_cloud_uses_the_same_validator_audit_and_mock_dispatcher():
    class Local:
        def generate(self, *_):
            raise AssertionError("Local inference should not be called")
        def close(self):
            pass

    class Cloud:
        configured = True
        def generate(self, *_):
            return LLMResult(json.dumps(output("open", intent="smart_home_control", device="door_servo")), 2,
                             provider="groq", model="test-model", request_id="req-test")
        def close(self):
            pass

    settings = Settings()
    router = CocoRouter(settings, local_client=Local(), cloud_client=Cloud())
    router.select_backend("cloud")
    firmware = MockFirmware()
    result = build_graph(router, settings, firmware).invoke({"transcript": "Mở cửa"})
    assert result["inference_backend"] == "cloud"
    assert result["inference_provider"] == "groq"
    assert result["inference_model"] == "test-model"
    assert result["semantic_audit"]["passed"]
    assert result["execution_results"][0]["simulated"] is True
    assert firmware.state["smart_home"]["door_servo"]["state"] == "open"
    assert validate_output(result["final_output"]).schema_version == "1.1"


def test_cloud_backend_bypasses_termux_fast_router_and_calls_cloud_llm():
    calls = []

    class Local:
        def generate(self, *_):
            raise AssertionError("Cloud selection must not call Local AI")
        def close(self):
            pass

    class Cloud:
        configured = True
        def generate(self, transcript, context):
            calls.append((transcript, context.get("persona")))
            return LLMResult(json.dumps({"schema_version": "1.1", "intent": "conversation",
                "commands": [], "response": "Tao là Rô."}), 2,
                provider="test-cloud", model="test-model", request_id="req-cloud")
        def close(self):
            pass

    settings = Settings(fast_router=True)
    router = CocoRouter(settings, local_client=Local(), cloud_client=Cloud())
    router.select_backend("cloud")
    try:
        result = build_graph(router, settings, MockFirmware(), speaker=lambda *_: None).invoke({"transcript": "xin chào"})
        assert len(calls) == 1
        assert calls[0] == ("xin chào", "roro")
        assert result["route_source"] == "llm"
        assert result["inference_backend"] == "cloud"
        assert result["inference_provider"] == "test-cloud"
        assert result["final_response"].startswith("Tao là Rô.")
    finally:
        router.close()


def test_cloud_prompt_establishes_roro_identity_over_coco_default():
    messages = runtime_messages("Bạn là ai?", {"persona": "roro"},
                                Settings(prompt_variant="vietnamese", fast_router=True))
    system = messages[0]["content"]
    assert "Bạn là Rô" in system
    assert "không phải Cô cô" in system
    assert "Tao là Rô" in system


@pytest.mark.parametrize("candidate", [
    {"schema_version": "1.0", "intent": "smart_home_control", "commands": [], "response": "bad version"},
    output("turn_on", intent="smart_home_control", device="light_sensor"),
    output("close", intent="smart_home_control", device="door_servo"),
])
def test_invalid_or_semantically_mismatched_cloud_candidate_never_reaches_dispatch(candidate):
    class NoLocal:
        def generate(self, *_):
            raise AssertionError("cloud route expected")
        def close(self):
            pass

    class CandidateCloud:
        configured = True
        def generate(self, *_):
            return LLMResult(json.dumps(candidate), 1, provider="groq", model="mock")
        def close(self):
            pass

    settings = Settings()
    router = CocoRouter(settings, local_client=NoLocal(), cloud_client=CandidateCloud())
    router.select_backend("cloud")
    firmware = MockFirmware()
    result = build_graph(router, settings, firmware).invoke({"transcript": "Mở cửa"})
    assert result["error"]
    assert not result.get("execution_results")
    assert firmware.history == []


def test_router_refuses_cloud_selection_without_configured_backend():
    router = CocoRouter(Settings())
    with pytest.raises(ValueError, match="Cloud AI cần cấu hình"):
        router.select_backend("cloud")
    assert router.backend == "local"
    router.close()


@pytest.mark.parametrize("health_status", ["ok", "ready"])
def test_router_accepts_worker_health_status(health_status):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"status": health_status}))
    with httpx.Client(transport=transport) as http:
        router = CocoRouter(cloud_settings(), cloud_client=CloudBackendClient(cloud_settings(), http_client=http))
        assert router.cloud_healthy()
        router.close()


def test_cloud_can_use_free_local_piper_without_google_tts_key():
    settings = Settings(cloud_backend_url="https://worker.example/v1/ai/fallback",
                       cloud_device_id="coco-test", cloud_device_token="device-secret",
                       cloud_stt_key="stt-test", cloud_yolo_url="https://vision.example/predict",
                       cloud_yolo_key="vision-test", tts_backend="piper")
    router = CocoRouter(settings)
    assert router.cloud_configured
    router.close()


def test_cloud_endpoint_requires_https_and_no_embedded_credentials():
    with pytest.raises(ValueError, match="HTTPS"):
        Settings(cloud_backend_url="http://worker.invalid/v1/ai/fallback")
    with pytest.raises(ValueError, match="without embedded credentials"):
        Settings(cloud_backend_url="https://user:pass@worker.invalid/v1/ai/fallback")


def test_existing_simulation_api_switches_backend_without_replacing_runtime():
    settings = cloud_settings(memory_path=":memory:")
    app = Simulator(settings, client=type("Local", (), {"generate": lambda *_: None, "close": lambda *_: None})(),
                    detector=object(), speaker=lambda *args: args[1])
    server = make_server(app, 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        status = json.load(urllib.request.urlopen(base + "/api/status"))
        assert status["ai_backend"] == "local"
        assert status["cloud_available"] is True
        response = urllib.request.urlopen(urllib.request.Request(
            base + "/api/settings/ai-backend", data=json.dumps({"backend": "cloud"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST"))
        assert json.load(response)["ai_backend"] == "cloud"
        assert app.router.backend == "cloud"
        assert app.voice_gate.status()  # same voice runtime remains owned by Simulator
    finally:
        server.shutdown()
        server.server_close()
        app.close()


def test_cloud_inference_failure_switches_local_without_replaying_request(monkeypatch):
    class Local:
        def generate(self, *_):
            raise AssertionError('failed cloud request must not be replayed')
        def close(self):
            pass

    class FailingCloud:
        configured = True
        def generate(self, *_):
            raise InferenceError('quota_exhausted')
        def close(self):
            pass

    monkeypatch.setattr('workflow.nodes.synthesize_cloud_or_local', lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('mock cloud TTS failure')))
    settings = cloud_settings(memory_path=':memory:')
    app = Simulator(settings, client=Local(), detector=object(), speaker=lambda text, path, settings: path)
    app.router.cloud_client = FailingCloud()
    app.router.select_backend('cloud')
    try:
        result = app.chat('Xin chào')
        assert app.router.backend == 'local'
        assert result['final_response'] == 'Tao mất kết nối rồi, từ giờ mày sẽ phải nói chuyện với Cô Cô, con đệ của tao'
        assert result['final_output']['commands'] == []
        assert app.firmware.history == []
    finally:
        app.close()
