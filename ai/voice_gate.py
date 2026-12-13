"""Local transcript wake gate. No cloud STT and no fuzzy wake matching."""
import re
import unicodedata
from threading import RLock
from time import monotonic
from ai.prompt_builder import normalize

WAKE = re.compile(r'^(?:co co|coco)(?:\s+oi)?(?:\b|[,!?.])\s*[,!?.]?\s*')


class VoiceGate:
    def __init__(self, *, clock=monotonic, seconds=12):
        self.clock, self.seconds = clock, seconds
        self.deadline = 0
        self.lock = RLock()

    def status(self):
        with self.lock:
            return {'state': 'awaiting_command' if self.deadline > self.clock() else 'sleeping',
                    'remaining_ms': max(0, (self.deadline - self.clock()) * 1000)}

    def accept(self, transcript):
        with self.lock:
            transcript = unicodedata.normalize('NFC', transcript).strip()
            match = WAKE.match(normalize(transcript))
            if match:
                self.deadline = self.clock() + self.seconds
                command = transcript[match.end():].lstrip(' ,.!?')
                if command:
                    return {'accepted': True, 'command': command, 'wake_detected': True, **self.status()}
                return {'accepted': False, 'wake_detected': True, 'response': 'Coco đang nghe. Bạn nói lệnh nhé.', **self.status()}
            if self.deadline > self.clock():
                return {'accepted': True, 'command': transcript, 'wake_detected': False, **self.status()}
            return {'accepted': False, 'wake_detected': False, 'response': 'Đang chờ “cô cô”.', **self.status()}

    def complete(self, *, keep_listening=False):
        with self.lock:
            self.deadline = self.clock() + self.seconds if keep_listening else 0
