from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    base_url: str = "http://127.0.0.1:8080/v1"
    model: str = "local-model"
    temperature: float = 0
    max_tokens: int = 256
    timeout: float = 60
    retries: int = 0
    prompt_variant: str = "xml"
    execution_mode: str = "simulation"
    whisper_bin: str = ".runtime/whisper.cpp/build/bin/whisper-cli"
    whisper_model: str = "models/whisper/ggml-medium-q5_0.bin"
    whisper_threads: int = 4
    whisper_timeout: float = 180
    tts_bin: str = "espeak-ng"
    tts_voice: str = "vi"

    def __post_init__(self):
        if self.execution_mode != "simulation":
            raise ValueError("Only simulation is implemented; physical dispatch is disabled")
        if self.retries not in (0, 1):
            raise ValueError("LLM_RETRIES must be 0 or 1")
        if self.prompt_variant not in ("plain", "xml", "xml_examples"):
            raise ValueError("Unknown prompt variant")
        if self.max_tokens < 1 or self.timeout <= 0 or self.whisper_threads < 1:
            raise ValueError("Token, timeout and thread limits must be positive")

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / ".env", override=False)
        return cls(
            base_url=os.getenv("LLAMA_BASE_URL", cls.base_url),
            model=os.getenv("LLAMA_MODEL", cls.model),
            temperature=float(os.getenv("LLAMA_TEMPERATURE", "0")),
            max_tokens=int(os.getenv("LLAMA_MAX_TOKENS", "256")),
            timeout=float(os.getenv("LLAMA_TIMEOUT", "60")),
            retries=int(os.getenv("LLM_RETRIES", "0")),
            prompt_variant=os.getenv("PROMPT_VARIANT", "xml"),
            execution_mode=os.getenv("EXECUTION_MODE", "simulation"),
            whisper_bin=os.getenv("WHISPER_BIN", cls.whisper_bin),
            whisper_model=os.getenv("WHISPER_MODEL", cls.whisper_model),
            whisper_threads=int(os.getenv("WHISPER_THREADS", "4")),
            whisper_timeout=float(os.getenv("WHISPER_TIMEOUT", "180")),
            tts_bin=os.getenv("TTS_BIN", cls.tts_bin),
            tts_voice=os.getenv("TTS_VOICE", cls.tts_voice),
        )


def project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path
