"""Loopback WebSocket channel for all browser-to-simulator API traffic."""
import asyncio
import json
import struct
import uuid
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
        host = (socket.request.headers.get("Host") or "").split(":")[0]
        allowed_origins = {f"http://localhost:{self.http_port}", f"http://127.0.0.1:{self.http_port}"}
        if host:
            allowed_origins.add(f"http://{host}:{self.http_port}")
        if origin not in allowed_origins:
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
        voice_upload = None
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
                        elif value.get("type") in ("camera", "state"):
                            await socket.send(json.dumps(value, ensure_ascii=False))
                        continue
                    if isinstance(value, bytes):
                        if voice_upload:
                            request_id, voice_upload = voice_upload, None
                            if not 0 < len(value) <= 8_000_000:
                                await self._reply(socket, request_id, error="Audio vượt giới hạn 8 MB")
                                continue
                            try:
                                result = await asyncio.to_thread(self.simulator.voice, value)
                                await self._reply(socket, request_id, result)
                            except Exception as error:
                                await self._reply(socket, request_id, error=str(error))
                            continue
                        if len(value) < 5 or len(value) > 2_000_004:
                            await socket.send(json.dumps({"type": "error", "error": "Invalid camera frame"}))
                            continue
                        generation = struct.unpack("!I", value[:4])[0]
                        try:
                            status = await asyncio.to_thread(self.simulator.frame, generation, value[4:])
                            await socket.send(json.dumps({"type": "camera", "status": status}, ensure_ascii=False))
                        except Exception as error:
                            await socket.send(json.dumps({"type": "error", "error": str(error)}, ensure_ascii=False))
                        continue

                    request_id = None
                    try:
                        request = json.loads(value)
                        kind = request.get("type")
                        request_id = request.get("request_id")
                        if kind == "watch" and isinstance(request.get("job_id"), str):
                            watch_job = request["job_id"]
                            job = self.simulator.job(watch_job)
                            if request_id is None:  # Retain the original realtime watch envelope.
                                await socket.send(json.dumps({"type": "job", "job": job}, ensure_ascii=False))
                            else:
                                await self._reply(socket, request_id, {"job": job})
                        elif kind == "status":
                            await self._reply(socket, request_id, self.simulator.status())
                        elif kind == "memory":
                            await self._reply(socket, request_id, self.simulator.memory.snapshot())
                        elif kind == "memory_clear":
                            def clear_memory():
                                with self.simulator.lock:
                                    self.simulator.memory.clear()
                                return self.simulator.memory.snapshot()
                            await self._reply(socket, request_id, await asyncio.to_thread(clear_memory))
                        elif kind == "settings_backend":
                            selected = await asyncio.to_thread(self.simulator.select_inference_backend,
                                                               request.get("backend"))
                            await self._reply(socket, request_id, {"ai_backend": selected,
                                "cloud_available": self.simulator.router.cloud_configured,
                                "switch_notice": self.simulator.take_switch_notice()})
                        elif kind == "submit":
                            text = request.get("text")
                            decision = self.simulator.voice_gate.accept(text, self.simulator.router.backend)
                            if decision.get("wake_detected") and not decision["accepted"]:
                                await self._reply(socket, request_id, decision)
                            else:
                                result = self.simulator.submit(decision.get("command", text),
                                    request.get("observation_id"), wake_authorized=decision["accepted"])
                                await self._reply(socket, request_id, result)
                        elif kind == "chat":
                            result = await asyncio.to_thread(self.simulator.chat, request.get("text"),
                                                             request.get("observation_id"))
                            await self._reply(socket, request_id, result)
                        elif kind == "voice_start" and isinstance(request_id, str):
                            voice_upload = request_id
                        elif kind == "camera_status":
                            await self._reply(socket, request_id, self.simulator.camera_status())
                        elif kind == "camera_stop":
                            self.simulator.camera.stop()
                            await self._reply(socket, request_id, self.simulator.camera_status())
                        elif kind == "audio_get":
                            name = request.get("name", "")
                            if (len(name) != 36 or not name.endswith(".wav") or
                                any(c not in "0123456789abcdef" for c in name[:-4])):
                                raise ValueError("Audio not found")
                            audio = await asyncio.to_thread((self.simulator.audio / name).read_bytes)
                            await socket.send(b"\xa1" + uuid.UUID(request_id).bytes + audio)
                        else:
                            raise ValueError("Unknown WebSocket request")
                    except KeyError as error:
                        await self._reply(socket, request_id, error="Unknown job or missing field")
                    except Exception as error:
                        await self._reply(socket, request_id, error=str(error))
        except Exception:
            pass
        finally:
            unsubscribe()

    @staticmethod
    async def _reply(socket, request_id, result=None, error=None):
        payload = {"type": "response", "request_id": request_id}
        if error is not None:
            payload["error"] = error
        elif isinstance(result, dict) and "job_id" in result:
            payload["data"] = result
        elif isinstance(result, dict) and set(result) == {"job"}:
            payload["data"] = result
        else:
            payload["data"] = result
        await socket.send(json.dumps(payload, ensure_ascii=False))

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        async def start():
            self.server = await serve(self._handler, "127.0.0.1", self.port,
                                      max_size=8_000_000, ping_interval=20, ping_timeout=20,
                                      close_timeout=3)
            self.port = self.server.sockets[0].getsockname()[1]
            self.ready.set()
        self.loop.run_until_complete(start())
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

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
                await self.server.wait_closed()
                current = asyncio.current_task()
                pending = [task for task in asyncio.all_tasks() if task is not current]
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
            asyncio.run_coroutine_threadsafe(stop(), self.loop).result(timeout=15)
            self.loop.call_soon_threadsafe(self.loop.stop)
            if self.thread:
                self.thread.join(timeout=5)
