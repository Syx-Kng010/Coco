import json
import re
from datetime import datetime
from ai.cloud_media import synthesize_cloud_or_local
from langchain_core.runnables import RunnableConfig
from time import perf_counter
from zoneinfo import ZoneInfo

from ai.camera import CAMERA_SECONDS, camera_command
from ai.commands import audit, parse_commands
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
            return {"error": f"Input: {error}", "error_kind": "input", "recoverable": False}

    def context_node(state):
        backend = getattr(client, "backend", None)
        shared_state = firmware.snapshot()
        context = {"mode": settings.execution_mode, "state": shared_state,
                   "smart_home": shared_state["smart_home"],
                   "local_time": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
                   "weather": "unavailable_offline", 'remembered':memory.observe(state['transcript']),
                   'conversation':memory.snapshot()}
        if backend in ('local', 'cloud'):
            context['persona'] = 'roro' if backend == 'cloud' else 'coco'
        if hasattr(firmware, "safety_snapshot"):
            context["safety"] = firmware.safety_snapshot()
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
                output = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": message}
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
            return {"error": f"Vision input: {error}", "error_kind": "context", "recoverable": False}

    def router_node(state):
        if state.get("camera_control"):
            return {"raw_content": json.dumps(state["validated_output"], ensure_ascii=False), "route_source": "camera"}
        # Cloud selection must invoke the configured Cloud LLM. Keep the fast
        # deterministic path for Local AI, plus extended MQTT relays not yet in the Cloud Worker schema.
        backend = getattr(client, "backend", "local")
        proposal = resolve_local(state["transcript"], state["context"]) if settings.fast_router and backend != "cloud" else None
        if proposal is None and settings.execution_mode == "mqtt" and backend == "cloud":
            cand = parse_commands(state["transcript"])
            if cand and cand.get("commands") and all(c["device"] in {"main_light", "fan", "outlet", "auto_mode"} for c in cand["commands"]):
                proposal = cand
        if proposal:
            return {"raw_content": json.dumps(proposal, ensure_ascii=False), "route_source": "rules"}
        return {"route_source": "llm", "inference_backend": backend,
                "prompt_messages": runtime_messages(state["transcript"], state["context"], settings)}

    def audit_node(state):
        proposed = state["validated_output"]
        if vision_requested(state["transcript"]) and proposed["commands"]:
            # A vision question can describe evidence, never actuate anything.
            proposed = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": "Coco đang xem hình."}
        checked = audit(state["transcript"], proposed)
        if not checked["passed"]:
            return {"semantic_audit": checked, "error": "Semantic audit: " + checked["reason"],
                    "error_kind": "semantic_audit", "recoverable": False}
        return {"semantic_audit": checked, "validated_output": proposed}

    def llm_node(state):
        attempts = state.get("attempts", 0) + 1
        try:
            backend = state.get("inference_backend", "local")
            if hasattr(client, "generate_for_backend"):
                result = client.generate_for_backend(backend, state["transcript"], state["context"])
            else:
                result = client.generate(state["transcript"], state["context"])
            previous = state.get("llm_usage", {})
            return {"raw_content": result.content, "attempts": attempts, "error": "", "error_kind": "",
                    "inference_backend": backend, "inference_provider": getattr(result, "provider", backend),
                    "inference_model": getattr(result, "model", settings.model),
                    "inference_request_id": getattr(result, "request_id", ""),
                    "llm_usage": {"prompt_tokens": previous.get("prompt_tokens", 0) + result.prompt_tokens,
                                  "completion_tokens": previous.get("completion_tokens", 0) + result.completion_tokens,
                                  "server_timings": result.timings}}
        except Exception as error:
            # Never replay timed-out requests or failed hardware actions.
            return {"attempts": attempts, "error": f"LLM: {error}", "error_kind": "inference", "recoverable": False}

    def validator_node(state):
        try:
            data = parse_output(state["raw_content"])
        except Exception as error:
            return {"error": f"JSON parsing: {error}", "error_kind": "json_parse", "recoverable": True}
        try:
            output = validate_output(data)
        except Exception as error:
            return {"error": f"Schema validation: {error}", "error_kind": "schema_validation", "recoverable": True}
        return {"raw_output": data, "validated_output": output.model_dump(), "error": "",
                "error_kind": "", "recoverable": False}

    def dispatch_node(state):
        try:
            results = dispatch(validate_output(state["validated_output"]), firmware)
            return {"execution_results": results}
        except Exception as error:
            return {"error": f"Dispatch: {error}", "error_kind": "dispatch", "recoverable": False}

    def failure_output(state):
        kind = state.get("error_kind")
        messages = {
            "input": "Yêu cầu đầu vào không hợp lệ; chưa có lệnh nào được xử lý.",
            "context": "Coco không thể chuẩn bị ngữ cảnh cho yêu cầu; chưa có lệnh nào được xử lý.",
            "inference": "AI backend không thể trả lời yêu cầu; chưa có lệnh nào được xử lý.",
            "json_parse": "AI trả về JSON không đọc được; chưa có lệnh nào được xử lý.",
            "schema_validation": "Phản hồi AI không đáp ứng Schema 1.1; chưa có lệnh nào được xử lý.",
            "dispatch": "Mô phỏng không hoàn tất việc thực thi lệnh; hãy kiểm tra trạng thái thiết bị mô phỏng.",
            "tts": "Yêu cầu đã được xử lý nhưng Coco không tạo được âm thanh.",
        }
        if kind == "semantic_audit":
            reason = state.get("semantic_audit", {}).get("reason", "Semantic Audit từ chối lệnh.")
            return safe_output(reason + " Không có lệnh nào được gửi tới dispatcher.")
        return safe_output(messages.get(kind, "Coco gặp lỗi khi xử lý yêu cầu; chưa có lệnh nào được xử lý."))

    def response_node(state):
        if state.get("error"):
            output = failure_output(state)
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
                output = {"schema_version": "1.1", "intent": "conversation", "commands": [], "response": message}
            elif output["commands"]:
                results = state.get("execution_results", [])
                success = len(results) == len(output["commands"]) and all(
                    r["status"] == "success" for r in results)
                if settings.execution_mode == "mqtt":
                    output["response"] = ("Đã thực hiện lệnh trên nhà thông minh." if success else
                                          "Chưa gửi được lệnh tới nhà thông minh; hãy kiểm tra kết nối MQTT.")
                else:
                    output["response"] = ("Đã thực hiện yêu cầu trong mô phỏng." if success else
                                          "Mô phỏng chưa hoàn tất yêu cầu; một số lệnh có thể đã thực hiện.")
        if vision_requested(state.get("transcript", "")) and not state.get("camera_control"):
            camera.stop()
        backend = state.get('inference_backend', getattr(client, 'backend', 'local'))
        persona = state.get('context', {}).get('persona')
        response = output['response']
        original_response = response
        if persona == 'roro' and not state.get('error'):
            response = (response.replace('Coco', 'Roro').replace('Tôi', 'Tao').replace('tôi', 'tao')
                        .replace('Mình', 'Tao').replace('mình', 'tao')
                        .replace('Bạn', 'Mày').replace('bạn', 'mày'))
            response = response.replace('đã thực hiện', 'tao đã xử lý').replace('chưa thực hiện', 'tao chưa xử lý')
            if not any(phrase in response.lower() for phrase in ('lười', 'ngốc', 'đồ ngốc')) and len(response) < 1450:
                response += ' Đúng là lười.'
            output['response'] = response
        elif persona == 'coco' and not state.get('error'):
            response = (response.replace('Coco', 'Cô cô').replace('Roro', 'anh Rô')
                        .replace('Bạn', 'Ngài').replace('bạn', 'ngài'))
            response = response.replace('Đã thực hiện', 'Tôi đã thực hiện').replace('Cô cô đã nhớ', 'Tôi đã nhớ')
            if not any(pronoun in response.lower() for pronoun in ('tôi', 'mình')) and len(response) < 1450:
                response = 'Tôi xin thưa ngài: ' + response
            output['response'] = response
        try:
            validate_output(output)
        except Exception:
            output['response'] = original_response
        return {"final_output": output, "final_response": output["response"]}

    def tts_node(state):
        if not state.get("tts_output"):
            return {}
        try:
            backend = state.get('inference_backend', getattr(client, 'backend', 'local'))
            if backend == 'cloud':
                path = synthesize_cloud_or_local(state["final_response"], state["tts_output"], settings, speaker)
            else:
                path = speaker(state["final_response"], state["tts_output"], settings)
            return {"audio_output": path}
        except Exception as error:
            if backend == 'cloud':
                notice = 'Tao mất kết nối rồi, từ giờ mày sẽ phải nói chuyện với thằng thằng đệ Cô cô của tao'
                try:
                    client.select_backend('local')
                    client.suspend_cloud(60)
                    output = dict(state['final_output'])
                    output['response'] = notice
                    validate_output(output)
                    path = speaker(notice, state["tts_output"], settings)
                    return {'final_output': output, 'final_response': notice,
                            'audio_output': path}
                except Exception as fallback_error:
                    error = fallback_error
            return {"error": f"TTS: {error}", "error_kind": "tts"}

    def memory_node(state):
        memory.remember(state)
        return {'memory':memory.snapshot()}

    functions = {"input": input_node, "context": context_node, "llm": llm_node,
                 "router": router_node, "validator": validator_node, "audit": audit_node, "dispatch": dispatch_node,
                 "response": response_node, "tts": tts_node, 'memory':memory_node}
    return {name: timed(name, function) for name, function in functions.items()}
