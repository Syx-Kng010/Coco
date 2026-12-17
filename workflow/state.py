from typing import TypedDict


class CocoState(TypedDict, total=False):
    transcript: str
    audio_path: str
    detections_path: str
    context: dict
    raw_content: str
    raw_output: dict
    validated_output: dict
    execution_results: list[dict]
    final_output: dict
    final_response: str
    attempts: int
    error: str
    error_kind: str
    recoverable: bool
    timings_ms: dict[str, float]
    llm_usage: dict
    tts_output: str
    audio_output: str
    camera_control: bool
    camera: dict
    captured_camera: dict
    semantic_audit: dict
    route_source: str
    inference_backend: str
    inference_provider: str
    inference_model: str
    inference_request_id: str
    wake_authorized: bool
    prompt_messages: list[dict]
    memory: dict
