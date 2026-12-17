"""Loopback WebSocket channel for simulator job and camera updates."""
import asyncio
import json
import struct
from threading import Event, Thread

from websockets.asyncio.server import serve


class RealtimeServer:
    def __init__(self, simulator, http_port=7860, port=7861):
        self.simulator = simulator
        self.http_port = http_port
        self.port = port
        self.loop = None
        self.server = None
        self.thread = None
        self.ready = Event()

    async def _handler(self, socket):
        origin = socket.request.headers.get("Origin")
        if origin not in {f"http://localhost:{self.http_port}", f"http://127.0.0.1:{self.http_port}"}:
            await socket.close(1008, "Origin rejected")
            return
        queue = asyncio.Queue(maxsize=32)
        loop = asyncio.get_running_loop()

        def notify(event):
            def enqueue():
                if queue.full():
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                queue.put_nowait(event)
            loop.call_soon_threadsafe(enqueue)

        unsubscribe = self.simulator.subscribe(notify)
        watch_job = None
        try:
            while True:
                incoming = asyncio.create_task(socket.recv())
                update = asyncio.create_task(queue.get())
                done, pending = await asyncio.wait((incoming, update), return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
                for task in done:
                    value = task.result()
                    if task is update:
                        if value.get("type") == "job" and value.get("job", {}).get("id") == watch_job:
                            await socket.send(json.dumps(value, ensure_ascii=False))
                        elif value.get("type") == "camera":
                            await socket.send(json.dumps(value, ensure_ascii=False))
                    elif isinstance(value, bytes):
                        if len(value) < 5 or len(value) > 2_000_004:
                            await socket.send(json.dumps({"type": "error", "error": "Invalid camera frame"}))
                            continue
                        generation = struct.unpack("!I", value[:4])[0]
                        try:
                            status = self.simulator.frame(generation, value[4:])
                            await socket.send(json.dumps({"type": "camera", "status": status}, ensure_ascii=False))
                        except Exception as error:
                            await socket.send(json.dumps({"type": "error", "error": str(error)}, ensure_ascii=False))
                    else:
                        try:
                            request = json.loads(value)
                        except (TypeError, json.JSONDecodeError):
                            await socket.send(json.dumps({"type": "error", "error": "Invalid message"}))
                            continue
                        if request.get("type") == "watch" and isinstance(request.get("job_id"), str):
                            watch_job = request["job_id"]
                            try:
                                await socket.send(json.dumps({"type": "job", "job": self.simulator.job(watch_job)}, ensure_ascii=False))
                            except KeyError:
                                await socket.send(json.dumps({"type": "error", "error": "Unknown job"}))
                        elif request.get("type") == "camera_stop":
                            self.simulator.camera.stop()
                            await socket.send(json.dumps({"type": "camera", "status": self.simulator.camera_status()}, ensure_ascii=False))
        except Exception:
            pass
        finally:
            unsubscribe()

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        async def start():
            self.server = await serve(self._handler, "127.0.0.1", self.port,
                                      max_size=2_000_004, ping_interval=20, ping_timeout=20)
            self.port = self.server.sockets[0].getsockname()[1]
            self.ready.set()
        self.loop.run_until_complete(start())
        self.loop.run_forever()

    def start(self):
        self.thread = Thread(target=self._run, name="coco-websocket", daemon=True)
        self.thread.start()
        if not self.ready.wait(5):
            raise RuntimeError("WebSocket server did not start")
        return self

    def close(self):
        if self.loop and self.server:
            async def stop():
                self.server.close()
                await asyncio.sleep(0.05)
            asyncio.run_coroutine_threadsafe(stop(), self.loop).result(timeout=3)
            self.loop.call_soon_threadsafe(self.loop.stop)
            if self.thread:
                self.thread.join(timeout=2)
