"""Explicit, time-limited camera sessions, independent of LLM latency."""
import re
from threading import RLock, Timer
from time import monotonic

from ai.prompt_builder import normalize

CAMERA_SECONDS = 30
CAMERA_TIMEOUT_MESSAGE = "Coco tat cam day"


def camera_command(text):
    text = normalize(text).strip(" .!?\n")
    match = re.fullmatch(r"(?:(?:co co|coco)[ ,]+(?:oi[ ,]+)?)?(?:hay\s+)?(bat|tat|mo|dong) (?:camera|cam)(?:\s+(?:di|len|nhe|nha))?", text)
    return {"bat": "start", "mo": "start", "tat": "stop", "dong": "stop"}.get(match[1]) if match else None


class CameraSession:
    def __init__(self, *, clock=monotonic, schedule=True, on_timeout=None):
        self.clock, self.schedule, self.on_timeout = clock, schedule, on_timeout
        self.lock = RLock()
        self.deadline = 0
        self.generation = 0
        self.timer = None
        self.detections = []
        self.events = []

    def start(self):
        with self.lock:
            self._expire()
            if self.deadline:  # Repeating the command cannot extend the window.
                return self.snapshot()
            self.generation += 1
            self.deadline = self.clock() + CAMERA_SECONDS
            self.detections = []
            if self.schedule:
                self.timer = Timer(CAMERA_SECONDS, self._timeout, args=(self.generation,))
                self.timer.daemon = True
                self.timer.start()
            return self.snapshot()

    def _timeout(self, generation):
        with self.lock:
            if generation == self.generation:
                self._expire()

    def _expire(self):
        if self.deadline and self.clock() >= self.deadline:
            self.stop()
            event = {"id": len(self.events) + 1, "generation": self.generation,
                     "response": CAMERA_TIMEOUT_MESSAGE}
            self.events.append(event)
            if self.on_timeout:
                self.on_timeout(dict(event))

    def stop(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self.deadline = 0
            self.detections = []

    def snapshot(self):
        with self.lock:
            self._expire()
            return {"active": bool(self.deadline), "generation": self.generation,
                    "remaining_ms": max(0, (self.deadline - self.clock()) * 1000) if self.deadline else 0,
                    "detections": list(self.detections), "events": [dict(event) for event in self.events[-32:]]}

    def accept(self, generation, detections):
        with self.lock:
            self._expire()
            if not self.deadline or generation != self.generation:
                return False
            self.detections = list(detections)
            return True
