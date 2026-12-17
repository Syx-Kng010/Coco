import json
from pathlib import Path
import wave

import httpx
import pytest

from ai.llama_client import InferenceError, LlamaClient
from ai.whisper_engine import transcribe
from config.settings import ROOT, Settings
from evaluation.evaluator import evaluate
from core.validator import load_schema
from evaluation.metrics import percentile, word_error_rate
from tests.test_safety import output
from tests.test_workflow import FakeClient


def test_llama_schema_non_thinking_and_single_http_request():
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "test", "object": "chat.completion", "created": 0,
            "model": "local-model", "choices": [{"index": 0, "finish_reason": "stop",
              "message": {"role": "assistant", "content": json.dumps(output())}}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80}})
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        client = LlamaClient(Settings(), http_client=http)
        result = client.generate("Đi tới", {})
    assert len(requests) == 1
    assert requests[0]["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert requests[0]["chat_template_kwargs"] == {"enable_thinking": False}
    assert requests[0]["reasoning_effort"] == "none"
    assert result.completion_tokens == 30


def test_sdk_does_not_retry_503():
    requests = []
    def respond(request):
        requests.append(request)
        return httpx.Response(503, json={"error": {"message": "unavailable"}})
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        with pytest.raises(Exception):
            LlamaClient(Settings(), http_client=http).generate("Đi tới", {})
    assert len(requests) == 1


@pytest.mark.parametrize("finish,reasoning", [("length", None), ("stop", "unexpected thinking")])
def test_truncated_or_thinking_response_is_rejected(finish, reasoning):
    def respond(request):
        return httpx.Response(200, json={"id": "x", "object": "chat.completion", "created": 0,
            "model": "local-model", "choices": [{"index": 0, "finish_reason": finish, "message": {
                "role": "assistant", "content": json.dumps(output()), "reasoning_content": reasoning}}]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        with pytest.raises(InferenceError):
            LlamaClient(Settings(), http_client=http).generate("Đi tới", {})


def test_whisper_reads_text_file_instead_of_stdout(tmp_path, monkeypatch):
    audio = tmp_path / "command.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\0\0" * 1600)
    binary, model = tmp_path / "whisper-cli", tmp_path / "model.bin"
    binary.touch()
    model.touch()
    def run(command, **kwargs):
        assert "-ng" in command
        Path(command[command.index("-of") + 1] + ".txt").write_text("  Lùi lại.\n", encoding="utf-8")
    monkeypatch.setattr("ai.whisper_engine.subprocess.run", run)
    assert transcribe(str(audio), Settings(stt_backend="whisper.cpp", whisper_bin=str(binary), whisper_model=str(model))) == "Lùi lại."


def test_benchmark_records_failures_in_accuracy_and_latency(tmp_path):
    cases = [
        {"id": "V11-robot", "group": "robot_control", "transcript": "Lùi lại",
         "expected": {"intent": "robot_control", "commands": [
             {"device": "drive", "action": "backward", "parameters": {}}]}},
        {"id": "V11-conversation", "group": "conversation", "transcript": "Xin chào",
         "expected": {"intent": "conversation", "commands": []}},
    ]
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases))
    greeting = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "Chào."}
    client = FakeClient(greeting, output("backward"), "broken")
    directory, summary = evaluate(Settings(), cases_path=path, repeats=1,
                                  output_dir=tmp_path / "results", client=client)
    assert summary["count"] == 2
    assert summary["task_accuracy"] == .5
    assert summary["errors"] == 1
    assert len(client.calls) == 3  # one warm-up + two measured requests
    rows = [json.loads(line) for line in (directory / "requests.jsonl").read_text().splitlines()]
    assert all(r["latency_ms"] > 0 for r in rows)
    assert rows[1]["json_valid"] is False
    assert json.loads((directory / "manifest.json").read_text())["resources_include_server"] is False


def test_frozen_v10_evaluation_is_not_silently_mixed_with_v11(tmp_path):
    cases = json.loads((ROOT / "evaluation/test_cases.json").read_text())[:1]
    path = tmp_path / "legacy-cases.json"
    path.write_text(json.dumps(cases))
    with pytest.raises(ValueError, match="frozen evaluation set uses the v1.0"):
        evaluate(Settings(), cases_path=path, repeats=1, output_dir=tmp_path / "results", client=FakeClient())


def test_metrics_for_vietnamese_and_tail_latency():
    assert word_error_rate("Lùi lại!", "lùi lại") == 0
    assert word_error_rate("lùi lại", "quay trái") == 1
    assert percentile([1, 2, 3, 100], .95) == pytest.approx(85.45)


def test_workflow_business_failure_preserves_json_and_schema_metrics(tmp_path):
    case = {"id": "V11-invalid-business", "group": "robot_control", "transcript": "Tiến lên",
            "expected": {"intent": "robot_control", "commands": [
                {"device": "drive", "action": "forward", "parameters": {}}]}}
    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps([case]))
    greeting = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "Chào."}
    invalid_business = {"schema_version": "1.1", "intent": "robot_control", "commands": [], "response": "Đi tới."}
    directory, summary = evaluate(Settings(), cases_path=cases, repeats=1, output_dir=tmp_path / "results",
                                  workflow=True, client=FakeClient(greeting, invalid_business))
    assert summary["json_validity"] == summary["schema_validity"] == 1
    assert summary["business_validity"] == summary["task_accuracy"] == 0
    assert summary["errors"] == 1
    row = json.loads((directory / "requests.jsonl").read_text())
    assert row["actual_output"] == invalid_business
    assert row["execution_results"] == []


def test_runtime_fallback_grammar_forbids_actuator_commands():
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={'id':'x','object':'chat.completion','created':0,'model':'x',
            'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant',
            'content':json.dumps({'schema_version':'1.1','intent':'conversation','commands':[],'response':'Cảm ơn bạn.'})}}]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        LlamaClient(Settings(fast_router=True),http_client=http).generate('Cảm ơn bạn',{})
    schema = requests[0]['response_format']['json_schema']['schema']
    assert schema['properties']['commands']['maxItems'] == 0
    assert 'robot_control' not in schema['properties']['intent']['enum']
    assert 'Cô cô' not in requests[0]['messages'][1]['content']
    assert load_schema()['properties']['commands']['maxItems'] == 4
