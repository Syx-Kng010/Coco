"""Coco Cloud Backend adapter; provider credentials stay in Worker Secrets."""
import json
import math
from time import perf_counter
from uuid import uuid4

import httpx

from ai.llama_client import InferenceError, LLMResult
from config.settings import Settings


CLOUD_SMART_HOME_KEYS = ("door_servo", "water_pump")
CLOUD_SENSOR_KEYS = (
    "light_sensor", "environment_sensor", "tank_distance_sensor",
    "door_distance_sensor", "flow_sensor",
)
CLOUD_SAFETY_KEYS = (
    "water_level_safe", "water_pump_max_runtime_seconds", "door_servo_angle_limits",
)


class CloudBackendClient:
    def __init__(self, settings: Settings, *, http_client=None):
        self.settings = settings
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(
            timeout=settings.cloud_timeout, follow_redirects=False,
        )

    @property
    def configured(self):
        return self.settings.cloud_backend_configured

    def generate(self, transcript: str, context: dict) -> LLMResult:
        if not self.configured:
            raise InferenceError("Cloud AI chưa được cấu hình endpoint HTTPS và thông tin xác thực Coco.")
        request_id = uuid4().hex
        body = {
            "request_id": request_id,
            "device_id": self.settings.cloud_device_id,
            "schema_version": "1.1",
            "user_input": {"text": transcript},
            "context": self._context(context),
            "timeout_ms": max(100, min(int(self.settings.cloud_timeout * 1000), 30000)),
        }
        started = perf_counter()
        try:
            response = self.client.post(
                self.settings.cloud_backend_url,
                headers={"Authorization": f"Bearer {self.settings.cloud_device_token}"},
                json=body,
                timeout=self.settings.cloud_timeout,
            )
        except httpx.TimeoutException as error:
            raise InferenceError("Cloud Backend hết thời gian chờ.") from error
        except httpx.HTTPError as error:
            raise InferenceError("Không thể kết nối Cloud Backend qua HTTPS.") from error

        if response.status_code == 429:
            raise InferenceError("Cloud Backend/provider đang giới hạn yêu cầu hoặc hết quota.")
        if response.status_code >= 500:
            raise InferenceError("Cloud Backend/provider hiện không khả dụng.")
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError) as error:
            raise InferenceError("Cloud Backend trả về JSON không hợp lệ.") from error
        if response.status_code < 200 or response.status_code >= 300:
            code = payload.get("error_code") if isinstance(payload, dict) else None
            raise InferenceError(f"Cloud Backend từ chối yêu cầu ({code or response.status_code}).")
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            code = payload.get("error_code") if isinstance(payload, dict) else None
            raise InferenceError(f"Cloud Backend trả trạng thái không hợp lệ ({code or 'invalid_response'}).")
        if payload.get("request_id") != request_id:
            raise InferenceError("Cloud Backend response không khớp request_id.")
        structured = payload.get("structured_output")
        provider, model = payload.get("provider"), payload.get("model")
        if not isinstance(structured, dict) or not isinstance(provider, str) or not isinstance(model, str):
            raise InferenceError("Cloud Backend thiếu structured_output hoặc provider/model metadata.")
        elapsed = (perf_counter() - started) * 1000
        return LLMResult(json.dumps(structured, ensure_ascii=False), elapsed,
                         provider=provider, model=model, request_id=request_id)

    @staticmethod
    def _context(context):
        """Send only allowlisted, relevant simulation context to the backend."""
        state = context.get("state", {}) if isinstance(context, dict) else {}
        result = {"mode": "simulation"}
        if context.get("persona") in ("coco", "roro"):
            result["persona"] = context["persona"]
        if isinstance(state, dict):
            safe_state = {}
            if isinstance(state.get("robot"), dict):
                safe_state["robot"] = {k: v for k, v in state["robot"].items() if k == "drive"}
            if isinstance(state.get("smart_home"), dict):
                safe_state["smart_home"] = {
                    k: v for k, v in state["smart_home"].items() if k in CLOUD_SMART_HOME_KEYS
                }
            if isinstance(state.get("sensors"), dict):
                result["sensors"] = {
                    k: v for k, v in state["sensors"].items() if k in CLOUD_SENSOR_KEYS
                }
            result["state"] = safe_state
        safety = context.get("safety") if isinstance(context, dict) else None
        if isinstance(safety, dict):
            safe_safety = {k: v for k, v in safety.items() if k in CLOUD_SAFETY_KEYS}
            bounds = safe_safety.get("door_servo_angle_limits")
            if isinstance(bounds, (tuple, list)) and len(bounds) == 2:
                safe_safety["door_servo_angle_limits"] = {"min": bounds[0], "max": bounds[1]}
            result["safety"] = safe_safety
        for key, maximum in (("local_time", 64), ("weather", 40)):
            value = context.get(key) if isinstance(context, dict) else None
            if isinstance(value, str):
                result[key] = value[:maximum]
        camera = context.get("camera") if isinstance(context, dict) else None
        if isinstance(camera, dict):
            remaining = camera.get("remaining_ms", 0)
            result["camera"] = {
                "active": bool(camera.get("active")),
                "remaining_ms": max(0, int(remaining)) if isinstance(remaining, (int, float)) and math.isfinite(remaining) else 0,
                "captured_before_stt": bool(camera.get("captured_before_stt", False)),
            }
        detections = context.get("detections") if isinstance(context, dict) else None
        if isinstance(detections, list):
            result["detections"] = [
                {"label": item["label"][:80], "confidence": item["confidence"], "bbox": list(item["bbox"])}
                for item in detections[:32]
                if isinstance(item, dict) and isinstance(item.get("label"), str) and item["label"] and
                isinstance(item.get("confidence"), (int, float)) and math.isfinite(item["confidence"]) and
                0 <= item["confidence"] <= 1 and isinstance(item.get("bbox"), (list, tuple)) and
                len(item["bbox"]) == 4 and all(isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1
                                                for value in item["bbox"])
            ]
        conversation = context.get("conversation") if isinstance(context, dict) else None
        if isinstance(conversation, dict):
            facts = conversation.get("facts", {})
            recent = conversation.get("recent_turns", [])
            result["conversation"] = {
                "facts": {key: value[:100] for key, value in facts.items()
                          if key in {"user_name", "user_likes"} and isinstance(value, str)} if isinstance(facts, dict) else {},
                "recent_turns": [
                    {key: turn[key][:300] for key in ("user", "assistant")
                     if isinstance(turn, dict) and isinstance(turn.get(key), str)}
                    for turn in recent[-4:] if isinstance(turn, dict)
                ] if isinstance(recent, list) else [],
            }
        return result

    def close(self):
        if self._owns_client:
            self.client.close()
