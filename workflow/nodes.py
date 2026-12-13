import json
import re
from datetime import datetime
from langchain_core.runnables import RunnableConfig
from time import perf_counter
from zoneinfo import ZoneInfo

from ai.camera import CAMERA_SECONDS, camera_command
from ai.commands import audit
from ai.local_router import resolve_local
from ai.prompt_builder import normalize, runtime_messages, vision_requested
from ai.vision import load_detections
from core.dispatcher import dispatch
from core.parser import parse_output
from core.validator import safe_output, validate_output


def timed(name, function):
    def wrapper(state, config: RunnableConfig):
        progress = config.get("configurable", {}).get("progress")
        if progress:
            progress(name, "running", {})
        start = perf_counter()
        result = function(state)
        timings = {**state.get("timings_ms", {}), **result.get("timings_ms", {})}
        # Accumulate the node time when a single permitted retry occurs.
        timings[name] = timings.get(name, 0) + (perf_counter() - start) * 1000
        result["timings_ms"] = timings
        if progress:
            progress(name, "error" if result.get("error") else "done", result)
        return result
    return wrapper


def make_nodes(client, settings, firmware, transcriber, speaker, camera, memory):
    def input_node(state):
        try:
            text = state.get("transcript", "").strip()
            if state.get("audio_path"):
                text = transcriber(state["audio_path"], settings)
            if not text or len(text) > 1500:
                raise ValueError("Expected a nonempty request of at most 1500 characters")
            return {"transcript": text, "attempts": 0, "error": "", "recoverable": False,
                    "camera_control": False, "raw_content": ""}
        except Exception as error:
            return {"error": f"Input: {error}", "recoverable": False}

    def context_node(state):
        context = {"mode": "simulation", "state": firmware.snapshot(),
                   "local_time": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
                   "weather": "unavailable_offline", 'remembered':memory.observe(state['transcript']),
                   'conversation':memory.snapshot()}
        try:
            command = camera_command(state["transcript"])
            if command:
                if command == "start" and not (state.get("wake_authorized") or re.match(r"^(?:co co|coco)\b", normalize(state["transcript"]).strip())):
                    output = safe_output('Bạn gọi “cô cô” rồi nói bật camera nhé.')
                    return {"context": context, "camera_control": True, "validated_output": output, "camera": camera.snapshot()}
                if command == "start":
                    camera.start()
                    message = f"Coco bật camera tối đa {CAMERA_SECONDS} giây. Bạn đưa vật vào khung hình rồi hỏi nhé."
                else:
                    camera.stop()
                    message = "Coco tat cam day"
                output = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": message}
                validate_output(output)
                return {"context": context, "camera_control": True, "validated_output": output,
                        "camera": camera.snapshot()}
            snapshot = camera.snapshot()
            captured = state.get("captured_camera")
            observation = captured if captured and vision_requested(state["transcript"]) else snapshot
            context["camera"] = {k: observation[k] for k in ("active", "remaining_ms")}
            if captured and observation is captured:
                context["camera"]["captured_before_stt"] = True
            if vision_requested(state["transcript"]):
                path = state.get("detections_path")
                context["detections"] = (load_detections(path) if path else observation["detections"]) if observation["active"] else []
                # Freeze evidence and close the capture before prompt/inference.
                camera.stop()
                snapshot = camera.snapshot()
            return {"context": context, "camera": snapshot}
        except Exception as error:
            return {"error": f"Vision input: {error}", "recoverable": False}

    def router_node(state):
        if state.get("camera_control"):
            return {"raw_content": json.dumps(state["validated_output"], ensure_ascii=False), "route_source": "camera"}
        proposal = resolve_local(state["transcript"], state["context"]) if settings.fast_router else None
        if proposal:
            return {"raw_content": json.dumps(proposal, ensure_ascii=False), "route_source": "rules"}
        return {"route_source": "llm", "prompt_messages": runtime_messages(state["transcript"], state["context"], settings)}

    def audit_node(state):
        proposed = state["validated_output"]
        if vision_requested(state["transcript"]) and proposed["commands"]:
            # A vision question can describe evidence, never actuate anything.
            proposed = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": "Coco đang xem hình."}
        checked = audit(state["transcript"], proposed)
        if not checked["passed"]:
            return {"semantic_audit": checked, "error": "Semantic audit: " + checked["reason"], "recoverable": False}
        return {"semantic_audit": checked, "validated_output": proposed}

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
            output = safe_output(state.get("semantic_audit", {}).get("reason", "Mình chưa thể xử lý yêu cầu an toàn. Bạn vui lòng nói lại."))
        else:
            output = dict(state["validated_output"])
            if (vision_requested(state.get("transcript", "")) and not state.get("camera_control")
                    and output['intent'] == 'conversation'):
                # Describe detector evidence directly; small LLMs may echo prompt examples.
                context = state.get("context", {})
                detections = context.get("detections", [])
                labels = list(dict.fromkeys(detection["label"] for detection in detections))
                message = ("Coco thấy: " + ", ".join(labels) + "." if labels else
                           "Bạn nói bật camera rồi đưa vật vào khung hình nhé." if not context.get("camera", {}).get("active") else
                           "Coco chưa nhận ra vật rõ ràng. Bạn đưa vật gần hơn nhé.")
                output = {"schema_version": "1.0", "intent": "conversation", "commands": [], "response": message}
            elif output["commands"]:
                results = state.get("execution_results", [])
                success = len(results) == len(output["commands"]) and all(
                    r["status"] == "success" for r in results)
                output["response"] = ("Đã thực hiện yêu cầu trong mô phỏng." if success else
                                      "Mô phỏng chưa hoàn tất yêu cầu; một số lệnh có thể đã thực hiện.")
        if vision_requested(state.get("transcript", "")) and not state.get("camera_control"):
            camera.stop()
        return {"final_output": output, "final_response": output["response"]}

    def tts_node(state):
        if not state.get("tts_output"):
            return {}
        try:
            path = speaker(state["final_response"], state["tts_output"], settings)
            return {"audio_output": path}
        except Exception as error:
            return {"error": f"TTS: {error}"}

    def memory_node(state):
        memory.remember(state)
        return {'memory':memory.snapshot()}

    functions = {"input": input_node, "context": context_node, "llm": llm_node,
                 "router": router_node, "validator": validator_node, "audit": audit_node, "dispatch": dispatch_node,
                 "response": response_node, "tts": tts_node, 'memory':memory_node}
    return {name: timed(name, function) for name, function in functions.items()}
