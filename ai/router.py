"""Inference-only router. Voice, STT, validation, audit, dispatch and TTS stay in Coco."""
from threading import RLock

from ai.cloud_client import CloudBackendClient
from ai.llama_client import LlamaClient
from config.settings import Settings


class CocoRouter:
    BACKENDS = ("local", "cloud")

    def __init__(self, settings: Settings, *, local_client=None, cloud_client=None):
        self.settings = settings
        self.local_client = local_client or LlamaClient(settings)
        self.cloud_client = cloud_client or CloudBackendClient(settings)
        self._backend = "local"
        self._lock = RLock()

    @property
    def backend(self):
        with self._lock:
            return self._backend

    @property
    def cloud_configured(self):
        return bool(getattr(self.cloud_client, "configured", False))

    def select_backend(self, backend):
        if backend not in self.BACKENDS:
            raise ValueError("AI backend phải là local hoặc cloud.")
        if backend == "cloud" and not self.cloud_configured:
            raise ValueError("Cloud AI chưa sẵn sàng: cần cấu hình COCO_CLOUD_BACKEND_URL, COCO_CLOUD_DEVICE_ID và COCO_CLOUD_DEVICE_TOKEN.")
        with self._lock:
            self._backend = backend
            return self._backend

    def generate(self, transcript, context):
        return self.generate_for_backend(self.backend, transcript, context)

    def generate_for_backend(self, backend, transcript, context):
        if backend == "cloud":
            result = self.cloud_client.generate(transcript, context)
        elif backend == "local":
            result = self.local_client.generate(transcript, context)
        else:
            raise ValueError("Unknown inference backend")
        if not getattr(result, "provider", None):
            result.provider = backend
        if not getattr(result, "model", None):
            result.model = self.settings.model if backend == "local" else "unknown"
        return result

    def close(self):
        self.local_client.close()
        self.cloud_client.close()
