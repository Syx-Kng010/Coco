from dataclasses import dataclass, field
from time import perf_counter

from openai import OpenAI

from ai.prompt_builder import runtime_messages
from config.settings import Settings
from core.validator import load_schema


@dataclass
class LLMResult:
    content: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    timings: dict = field(default_factory=dict)
    provider: str = "local"
    model: str = ""
    request_id: str = ""


class InferenceError(RuntimeError):
    pass


class LlamaClient:
    def __init__(self, settings: Settings, *, http_client=None):
        self.settings = settings
        # OpenAI's implicit retries would violate our inference budget.
        self.client = OpenAI(base_url=settings.base_url, api_key="local",
                             timeout=settings.timeout, max_retries=0, http_client=http_client)

    def generate(self, transcript: str, context: dict) -> LLMResult:
        start = perf_counter()
        messages = runtime_messages(transcript, context, self.settings)
        schema = load_schema()
        if self.settings.fast_router:
            # Clear commands were already handled locally. Fallback can only speak.
            schema["properties"]["intent"]["enum"] = ["conversation", "clarification", "unsupported"]
            schema["properties"]["commands"]["maxItems"] = 0
        result = self.client.chat.completions.create(
            model=self.settings.model,
            messages=messages,
            response_format={"type": "json_schema", "json_schema": {
                "name": "coco_output", "strict": True, "schema": schema}},
            temperature=self.settings.temperature, max_tokens=self.settings.max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False},
                        "reasoning_effort": "none", "cache_prompt": True},
        )
        elapsed = (perf_counter() - start) * 1000
        if len(result.choices) != 1 or result.choices[0].finish_reason != "stop":
            raise InferenceError("Incomplete output or unexpected finish_reason")
        message = result.choices[0].message
        if getattr(message, "reasoning_content", None) or getattr(message, "reasoning", None):
            raise InferenceError("Thinking was not disabled by the model template")
        if not message.content:
            raise InferenceError("LLM returned empty content")
        usage = result.usage
        return LLMResult(message.content, elapsed,
                         usage.prompt_tokens if usage else 0,
                         usage.completion_tokens if usage else 0,
                         getattr(result, "timings", None) or {}, "local", self.settings.model)

    def close(self):
        self.client.close()
