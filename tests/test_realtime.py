import json
import struct
from threading import Lock

from websockets.sync.client import connect

from simulation.realtime import RealtimeServer


class FakeSimulator:
    def __init__(self):
        self.callbacks = set()
        self.lock = Lock()
        self.current = {"id": "job-1", "status": "running", "events": []}

    def subscribe(self, callback):
        with self.lock:
            self.callbacks.add(callback)
        def unsubscribe():
            with self.lock:
                self.callbacks.discard(callback)
        return unsubscribe

    def job(self, job_id):
        if job_id != self.current["id"]:
            raise KeyError(job_id)
        return self.current

    def frame(self, generation, body):
        return {"active": True, "generation": generation, "frame_bytes": len(body)}

    def publish(self, event):
        with self.lock:
            callbacks = tuple(self.callbacks)
        for callback in callbacks:
            callback(event)


def test_realtime_pushes_initial_job_and_progress_updates():
    simulator = FakeSimulator()
    realtime = RealtimeServer(simulator, http_port=17860, port=0).start()
    try:
        with connect(f"ws://127.0.0.1:{realtime.port}", origin="http://127.0.0.1:17860", proxy=None) as socket:
            socket.send(json.dumps({"type": "watch", "job_id": "job-1"}))
            first = json.loads(socket.recv(timeout=2))
            assert first["type"] == "job" and first["job"]["status"] == "running"
            simulator.current = {"id": "job-1", "status": "done", "events": [{"stage": "llm", "status": "done"}]}
            simulator.publish({"type": "job", "job": simulator.current})
            second = json.loads(socket.recv(timeout=2))
            assert second["job"]["status"] == "done"
            assert second["job"]["events"][0]["stage"] == "llm"
    finally:
        realtime.close()


def test_realtime_rejects_untrusted_origin():
    realtime = RealtimeServer(FakeSimulator(), http_port=17860, port=0).start()
    try:
        try:
            with connect(f"ws://127.0.0.1:{realtime.port}", origin="http://example.com", proxy=None) as socket:
                socket.recv(timeout=2)
        except Exception:
            pass
        else:
            raise AssertionError("untrusted browser origin connected")
    finally:
        realtime.close()


def test_realtime_transfers_camera_frame_as_binary():
    realtime = RealtimeServer(FakeSimulator(), http_port=17860, port=0).start()
    try:
        with connect(f"ws://127.0.0.1:{realtime.port}", origin="http://127.0.0.1:17860", proxy=None) as socket:
            socket.send(struct.pack("!I", 42) + b"jpeg-frame")
            result = json.loads(socket.recv(timeout=2))
            assert result == {"type": "camera", "status": {"active": True, "generation": 42, "frame_bytes": 10}}
    finally:
        realtime.close()
