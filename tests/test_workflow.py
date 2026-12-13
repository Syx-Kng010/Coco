import json

import pytest

from ai.llama_client import LLMResult
from config.settings import Settings
from simulation.mock_firmware import MockFirmware
from tests.test_safety import output
from workflow.graph import build_graph


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, transcript, context):
        self.calls.append((transcript, context))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return LLMResult(json.dumps(response) if isinstance(response, dict) else response, 1)

    def close(self):
        pass


def test_one_inference_then_simulated_ack():
    client, firmware = FakeClient(output("backward")), MockFirmware()
    result = build_graph(client, Settings(), firmware).invoke({"transcript": "Lùi lại"})
    assert len(client.calls) == result["attempts"] == 1
    assert firmware.state["robot"]["drive"] == "backward"
    assert "mô phỏng" in result["final_response"]
    assert result["execution_results"][0]["route"] == ["Mini-PC", "STM32A"]
    assert {"input", "context", "llm", "validator", "dispatch", "response", "tts"} <= result["timings_ms"].keys()


def test_greeting_never_dispatches():
    response = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": "Xin chào!"}
    client, firmware = FakeClient(response), MockFirmware()
    result = build_graph(client, Settings(), firmware).invoke({"transcript": "Xin chào"})
    assert not firmware.history
    assert result["final_response"] == "Xin chào!"


@pytest.mark.parametrize("response", ['{"intent":', output("open"), TimeoutError("server timed out")])
def test_invalid_output_or_transport_error_blocks_hardware(response):
    client, firmware = FakeClient(response), MockFirmware()
    result = build_graph(client, Settings(), firmware).invoke({"transcript": "Đi tới"})
    assert result["error"]
    assert not firmware.history
    assert not result["final_output"]["commands"]
    assert len(client.calls) == 1


def test_one_permitted_retry_only_for_validation():
    client = FakeClient("broken", output())
    result = build_graph(client, Settings(retries=1)).invoke({"transcript": "Đi tới"})
    assert len(client.calls) == result["attempts"] == 2
    assert not result["error"]


def test_retry_limit_exhaustion():
    client, firmware = FakeClient("broken", "broken again"), MockFirmware()
    result = build_graph(client, Settings(retries=1), firmware).invoke({"transcript": "Đi tới"})
    assert len(client.calls) == 2
    assert result["error"]
    assert not firmware.history


def test_timeout_not_retried_even_if_retry_enabled():
    client = FakeClient(TimeoutError())
    result = build_graph(client, Settings(retries=1)).invoke({"transcript": "Đi tới"})
    assert result["error"]
    assert len(client.calls) == 1


def test_failed_ack_does_not_claim_success():
    client = FakeClient(output())
    result = build_graph(client, Settings(), MockFirmware(fail_devices=["drive"])).invoke({"transcript": "Đi tới"})
    assert "chưa hoàn tất" in result["final_response"]


def test_camera_data_read_only_on_explicit_vision_request(tmp_path):
    response = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": "Chưa có ảnh."}
    client = FakeClient(response)
    result = build_graph(client, Settings()).invoke({"transcript": "Xin chào", "detections_path": str(tmp_path / "missing")})
    assert not result["error"]
    assert "detections" not in client.calls[0][1]


def test_yolo_context_on_explicit_request():
    from ai.camera import CameraSession
    from config.settings import ROOT
    client = FakeClient({"schema_version": "1.0", "intent": "conversation", "commands": [], "response": "Có cà chua."})
    graph = build_graph(client, Settings(), camera=CameraSession(schedule=False))
    graph.invoke({"transcript": "cô cô bật camera"})
    graph.invoke({"transcript": "Coco nhìn ảnh này", "detections_path": str(ROOT / "data/vision/tomato.json")})
    assert client.calls[0][1]["detections"][0]["label"] == "cà chua"


def test_audio_uses_stt_transcript_and_speaks_validated_ack(tmp_path):
    spoken = []
    client = FakeClient(output("backward"))
    def stt(path, settings):
        return "Lùi lại"
    def tts(text, destination, settings):
        spoken.append(text)
        return destination
    result = build_graph(client, Settings(), transcriber=stt, speaker=tts).invoke(
        {"audio_path": "prerecorded.wav", "tts_output": str(tmp_path / "speech.wav")})
    assert client.calls[0][0] == "Lùi lại"
    assert spoken == [result["final_response"]]
    assert "mô phỏng" in spoken[0]


def test_empty_input_never_calls_llm():
    client = FakeClient()
    result = build_graph(client, Settings()).invoke({"transcript": "  "})
    assert result["error"]
    assert not client.calls


def test_simulation_state_persists_between_requests():
    response = output("on", intent="smart_home_control", target="smart_home", device="light")
    query = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": "Đang bật."}
    client = FakeClient(response, query)
    graph = build_graph(client, Settings())
    graph.invoke({"transcript": "Bật đèn"})
    graph.invoke({"transcript": "Đèn đang bật không?"})
    assert client.calls[-1][1]["state"]["smart_home"]["light:living_room"]["state"] == "on"
