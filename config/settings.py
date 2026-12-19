from dataclasses import dataclass, field
from pathlib import Path
import os
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    base_url: str = "http://127.0.0.1:8080/v1"
    model: str = "local-model"
    temperature: float = 0
    max_tokens: int = 768
    timeout: float = 60
    retries: int = 0
    prompt_variant: str = "xml"
    execution_mode: str = "simulation"
    whisper_bin: str = ".runtime/whisper.cpp/build/bin/whisper-cli"
    whisper_model: str = "models/whisper/large-v3-turbo-ct2"
    whisper_threads: int = 4
    whisper_timeout: float = 180
    tts_bin: str = "espeak-ng"
    tts_voice: str = "vi"
    tts_backend: str = "espeak"
    tts_model: str = "models/tts/vi_VN-vais1000-medium.onnx"
    tts_style: str = 'cartoon'
    memory_path: str = 'data/memory/coco.sqlite3'
    whisper_url: str = ""
    stt_backend: str = "faster_whisper"
    stt_beam_size: int = 5
    stt_decoder_lm: str = 'config/stt/command-lm.json'
    stt_lm_weight: float = .4
    whisper_prompt: str = "Cô cô, Coco. Tiến, lùi, quay trái, quay phải, dừng. Xăng ti mét, mét, độ. Bật đèn, tắt quạt, phòng khách, phòng ngủ, bật camera."
    whisper_hotwords: str = "Coco, cô cô, tiến, lùi, xoay, quay, trái, phải, bật đèn, tắt đèn, bật quạt, tắt quạt, camera, xăngtimét, centimet, cm, mét, độ, vòng, phòng khách, phòng ngủ, nhiệt độ, độ ẩm"
    fast_router: bool = False
    cloud_backend_url: str = ""
    cloud_device_id: str = ""
    cloud_device_token: str = field(default="", repr=False)
    cloud_timeout: float = 30
    cloud_stt_url: str = "https://api.groq.com/openai/v1/audio/transcriptions"
    cloud_stt_key: str = field(default="", repr=False)
    cloud_stt_model: str = "whisper-large-v3"
    cloud_yolo_url: str = ""
    cloud_yolo_key: str = field(default="", repr=False)
    cloud_tts_key: str = field(default="", repr=False)
    cloud_tts_voice: str = "vi-VN-Chirp3-HD-Puck"
    mqtt_host: str = ""
    mqtt_port: int = 8883
    mqtt_user: str = ""
    mqtt_pass: str = field(default="", repr=False)
    mqtt_tls: bool = True
    mqtt_topic_cmd: str = "smarthome/cmd"
    mqtt_topic_telemetry: str = "smarthome/telemetry"
    mqtt_topic_status: str = "smarthome/status"
    pump_full_cm: float = 6.0

    def __post_init__(self):
        if self.execution_mode not in ("simulation", "mqtt"):
            raise ValueError("EXECUTION_MODE must be 'simulation' or 'mqtt'")
        if self.execution_mode == "mqtt" and not self.mqtt_host:
            raise ValueError("MQTT_HOST is required when EXECUTION_MODE=mqtt")
        if self.retries not in (0, 1):
            raise ValueError("LLM_RETRIES must be 0 or 1")
        if self.prompt_variant not in ("plain", "xml", "xml_examples", "vietnamese", "compact"):
            raise ValueError("Unknown prompt variant")
        if self.stt_backend not in ("whisper.cpp", "faster_whisper") or self.tts_backend not in ("espeak", "piper"):
            raise ValueError("Unknown STT/TTS backend")
        if self.tts_style not in ('natural','cartoon','gentle'):
            raise ValueError('Unknown TTS_STYLE')
        if self.stt_beam_size < 1:
            raise ValueError("STT_BEAM_SIZE must be positive")
        if self.stt_lm_weight < 0:
            raise ValueError("STT_LM_WEIGHT must be nonnegative")
        if self.max_tokens < 1 or self.timeout <= 0 or self.whisper_threads < 1 or self.cloud_timeout <= 0:
            raise ValueError("Token, timeout and thread limits must be positive")
        if self.cloud_backend_url:
            url = urlsplit(self.cloud_backend_url)
            if (url.scheme != "https" or not url.hostname or url.username or url.password or
                    url.path != "/v1/ai/fallback" or url.query or url.fragment):
                raise ValueError("COCO_CLOUD_BACKEND_URL must be the HTTPS /v1/ai/fallback endpoint without embedded credentials or query parameters")
        for name in ("cloud_stt_url", "cloud_yolo_url"):
            value = getattr(self, name)
            if value:
                url = urlsplit(value)
                if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
                    raise ValueError(f"{name} must be an HTTPS URL without embedded credentials or query parameters")

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / ".env", override=False)
        return cls(
            base_url=os.getenv("LLAMA_BASE_URL", cls.base_url),
            model=os.getenv("LLAMA_MODEL", cls.model),
            temperature=float(os.getenv("LLAMA_TEMPERATURE", "0")),
            max_tokens=int(os.getenv("LLAMA_MAX_TOKENS", "768")),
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
            tts_backend=os.getenv("TTS_BACKEND", cls.tts_backend),
            tts_model=os.getenv("TTS_MODEL", cls.tts_model),
            tts_style=os.getenv('TTS_STYLE',cls.tts_style),
            memory_path=os.getenv('MEMORY_PATH',cls.memory_path),
            whisper_url=os.getenv("WHISPER_URL", cls.whisper_url),
            stt_backend=os.getenv("STT_BACKEND", cls.stt_backend),
            stt_beam_size=int(os.getenv("STT_BEAM_SIZE", str(cls.stt_beam_size))),
            stt_decoder_lm=os.getenv('STT_DECODER_LM', cls.stt_decoder_lm),
            stt_lm_weight=float(os.getenv('STT_LM_WEIGHT', str(cls.stt_lm_weight))),
            whisper_prompt=os.getenv("WHISPER_PROMPT", cls.whisper_prompt),
            whisper_hotwords=os.getenv("WHISPER_HOTWORDS", cls.whisper_hotwords),
            fast_router=os.getenv("FAST_ROUTER", "0") == "1",
            cloud_backend_url=os.getenv("COCO_CLOUD_BACKEND_URL", "").strip().rstrip("/"),
            cloud_device_id=os.getenv("COCO_CLOUD_DEVICE_ID", "").strip(),
            cloud_device_token=os.getenv("COCO_CLOUD_DEVICE_TOKEN", "").strip(),
            cloud_timeout=float(os.getenv("COCO_CLOUD_TIMEOUT", "30")),
            cloud_stt_url=os.getenv("COCO_CLOUD_STT_URL", cls.cloud_stt_url).strip(),
            cloud_stt_key=os.getenv("COCO_CLOUD_STT_KEY", "").strip(),
            cloud_stt_model=os.getenv("COCO_CLOUD_STT_MODEL", cls.cloud_stt_model).strip(),
            cloud_yolo_url=os.getenv("COCO_CLOUD_YOLO_URL", "").strip(),
            cloud_yolo_key=os.getenv("COCO_CLOUD_YOLO_KEY", "").strip(),
            cloud_tts_key=os.getenv("COCO_CLOUD_TTS_KEY", "").strip(),
            cloud_tts_voice=os.getenv("COCO_CLOUD_TTS_VOICE", cls.cloud_tts_voice).strip(),
            mqtt_host=os.getenv("MQTT_HOST", "").strip(),
            mqtt_port=int(os.getenv("MQTT_PORT", "8883")),
            mqtt_user=os.getenv("MQTT_USER", "").strip(),
            mqtt_pass=os.getenv("MQTT_PASS", "").strip(),
            mqtt_tls=os.getenv("MQTT_TLS", "1") != "0",
            mqtt_topic_cmd=os.getenv("MQTT_TOPIC_CMD", cls.mqtt_topic_cmd).strip(),
            mqtt_topic_telemetry=os.getenv("MQTT_TOPIC_TELEMETRY", cls.mqtt_topic_telemetry).strip(),
            mqtt_topic_status=os.getenv("MQTT_TOPIC_STATUS", cls.mqtt_topic_status).strip(),
            pump_full_cm=float(os.getenv("PUMP_FULL_CM", "6")),
        )

    @property
    def cloud_backend_configured(self):
        return bool(self.cloud_backend_url and self.cloud_device_id and self.cloud_device_token)

    @property
    def cloud_stt_configured(self):
        return bool(self.cloud_stt_url and self.cloud_stt_key)

    @property
    def cloud_yolo_configured(self):
        return bool(self.cloud_yolo_url and self.cloud_yolo_key)

    @property
    def cloud_tts_configured(self):
        return bool(self.cloud_tts_key)


def project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path
