from datetime import datetime
from functools import wraps
from time import perf_counter
from zoneinfo import ZoneInfo

from ai.prompt_builder import vision_requested
from ai.vision import load_detections
from core.dispatcher import dispatch
from core.parser import parse_output
from core.validator import safe_output, validate_output


def timed(name, function):
    @wraps(function)
    def wrapper(state):
        start = perf_counter()
        result = function(state)
        timings = {**state.get("timings_ms", {}), **result.get("timings_ms", {})}
        # Accumulate the node time when a single permitted retry occurs.
        timings[name] = timings.get(name, 0) + (perf_counter() - start) * 1000
        result["timings_ms"] = timings
        return result
    return wrapper


def make_nodes(client, settings, firmware, transcriber, speaker):
    def input_node(state):
        try:
            text = state.get("transcript", "").strip()
            if state.get("audio_path"):
                text = transcriber(state["audio_path"], settings)
            if not text or len(text) > 1500:
                raise ValueError("Expected a nonempty request of at most 1500 characters")
            return {"transcript": text, "attempts": 0, "error": "", "recoverable": False}
        except Exception as error:
            return {"error": f"Input: {error}", "recoverable": False}

    def context_node(state):
        context = {"mode": "simulation", "state": firmware.snapshot(),
                   "local_time": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
                   "weather": "unavailable_offline"}
        try:
            if vision_requested(state["transcript"]):
                path = state.get("detections_path")
                context["detections"] = load_detections(path) if path else []
            return {"context": context}
        except Exception as error:
            return {"error": f"Vision input: {error}", "recoverable": False}

    def llm_node(state):
        attempts = state.get("attempts", 0) + 1
        try:
            result = client.generate(state["transcript"], state["context"])
            previous = state.get("llm_usage", {})
            return {"raw_content": result.content, "attempts": attempts, "error": "",
                    "llm_usage": {"prompt_tokens": previous.get("prompt_tokens", 0) + result.prompt_tokens,
                                  "completion_tokens": previous.get("completion_tokens", 0) + result.completion_tokens,
                                  "server_timings": result.timings}}
        except Exception as error:
            # Never replay timed-out requests or failed hardware actions.
            return {"attempts": attempts, "error": f"LLM: {error}", "recoverable": False}

    def validator_node(state):
        try:
            data = parse_output(state["raw_content"])
            output = validate_output(data)
            return {"raw_output": data, "validated_output": output.model_dump(), "error": "", "recoverable": False}
        except Exception as error:
            return {"error": f"Validation: {error}", "recoverable": True}

    def dispatch_node(state):
        try:
            results = dispatch(validate_output(state["validated_output"]), firmware)
            return {"execution_results": results}
        except Exception as error:
            return {"error": f"Dispatch: {error}", "recoverable": False}

    def response_node(state):
        if state.get("error"):
            output = safe_output("Mình chưa thể xử lý yêu cầu an toàn. Bạn vui lòng nói lại.")
        else:
            output = dict(state["validated_output"])
            if output["commands"]:
                results = state.get("execution_results", [])
                success = len(results) == len(output["commands"]) and all(
                    r["status"] == "success" for r in results)
                output["response"] = ("Đã thực hiện yêu cầu trong mô phỏng." if success else
                                      "Mô phỏng chưa hoàn tất yêu cầu; một số lệnh có thể đã thực hiện.")
        return {"final_output": output, "final_response": output["response"]}

    def tts_node(state):
        if not state.get("tts_output"):
            return {}
        try:
            path = speaker(state["final_response"], state["tts_output"], settings)
            return {"audio_output": path}
        except Exception as error:
            return {"error": f"TTS: {error}"}

    functions = {"input": input_node, "context": context_node, "llm": llm_node,
                 "validator": validator_node, "dispatch": dispatch_node,
                 "response": response_node, "tts": tts_node}
    return {name: timed(name, function) for name, function in functions.items()}
