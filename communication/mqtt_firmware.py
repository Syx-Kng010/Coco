"""EMQX Cloud TLS 8883 bridge connecting Coco's validated dispatcher to real STM32/ESP32-S3 hardware."""
from copy import deepcopy
import json
import ssl
from threading import Event, Lock, Timer
from time import monotonic

from config.hardware_safety import pump_max_runtime_seconds, servo_angle_limits
from core.validator import Command
from simulation.mock_firmware import MockFirmware, SENSOR_NAMES

RELAY_CHANNELS = {
    "water_pump": 1,
    "main_light": 2,
    "fan": 3,
    "outlet": 4,
}


def command_to_mqtt_payload(command: Command) -> str:
    if command.device == "door_servo":
        if command.action == "open":
            val = 90
        elif command.action == "close":
            val = 0
        else:
            val = max(0, min(180, int(round(command.parameters["angle"]))))
        return json.dumps({"cmd": "servo", "val": val})
    if command.device in RELAY_CHANNELS:
        val = 1 if command.action == "turn_on" else 0
        return json.dumps({"cmd": "relay", "ch": RELAY_CHANNELS[command.device], "val": val})
    if command.device == "auto_mode":
        val = 1 if command.action == "turn_on" else 0
        return json.dumps({"cmd": "auto", "val": val})
    raise ValueError(f"Unsupported MQTT device: {command.device}")


class MqttSmartHomeFirmware:
    """Drop-in replacement for MockFirmware that dispatches smart-home commands over EMQX TLS."""

    def __init__(self, settings, *, connect=True, on_state=None):
        self.settings = settings
        self.history = []
        self._lock = Lock()
        self._on_state = on_state
        self._connected = Event()
        self._pump_timer = None
        self._pump_started_at = None
        self.pump_runtime_limit_seconds = pump_max_runtime_seconds() or 60.0
        self.pump_full_cm = settings.pump_full_cm
        self.water_level_safe = True  # Demo-friendly default: block only when tank sensor reports full
        self.device_online = False
        self.last_telemetry_at = 0.0
        self.state = {
            "robot": {"drive": "stop"},
            "smart_home": {
                "door_servo": {"state": "closed", "angle": 0},
                "water_pump": {"state": "off"},
                "main_light": {"state": "off"},
                "fan": {"state": "off"},
                "outlet": {"state": "off"},
                "auto_mode": {"state": "off"},
            },
            "sensors": {
                **{name: {"value": None, "status": "unavailable"} for name in SENSOR_NAMES},
                "humidity_sensor": {"value": None, "status": "unavailable"},
            },
            "environment_extra": {"humidity": None},
        }
        self._client = None
        if connect:
            self._start_mqtt()

    def _start_mqtt(self):
        import paho.mqtt.client as mqtt

        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311)
        if self.settings.mqtt_user:
            client.username_pw_set(self.settings.mqtt_user, self.settings.mqtt_pass)
        if self.settings.mqtt_tls:
            client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=10)
        client.connect_async(self.settings.mqtt_host, self.settings.mqtt_port, keepalive=25)
        client.loop_start()
        self._client = client

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties=None):
        if reason_code == 0:
            self._connected.set()
            client.subscribe([(self.settings.mqtt_topic_telemetry, 0), (self.settings.mqtt_topic_status, 0)])

    def _on_disconnect(self, _client, _userdata, _flags, _reason_code, _properties=None):
        self._connected.clear()

    def _on_message(self, _client, _userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8").strip())
        except Exception:
            return
        if msg.topic == self.settings.mqtt_topic_telemetry:
            self.ingest_telemetry(data)
        elif msg.topic == self.settings.mqtt_topic_status:
            with self._lock:
                self.device_online = bool(data.get("online", False))

    def ingest_telemetry(self, d: dict):
        """Map STM32 telemetry JSON into Coco's sensor_telemetry and smart_home state."""
        if not isinstance(d, dict):
            return
        with self._lock:
            self.last_telemetry_at = monotonic()
            self.device_online = True
            sensors = self.state["sensors"]

            t = d.get("t")
            sensors["environment_sensor"] = (
                {"value": float(t), "status": "ok"} if isinstance(t, (int, float)) and not isinstance(t, bool)
                else {"value": None, "status": "unavailable"}
            )
            h = d.get("h")
            h_ok = isinstance(h, (int, float)) and not isinstance(h, bool)
            self.state["environment_extra"]["humidity"] = float(h) if h_ok else None
            sensors["humidity_sensor"] = (
                {"value": float(h), "status": "ok"} if h_ok else {"value": None, "status": "unavailable"}
            )

            light = d.get("light")
            sensors["light_sensor"] = (
                {"value": int(light), "status": "ok"} if isinstance(light, int) and not isinstance(light, bool)
                else {"value": None, "status": "unavailable"}
            )

            tank = d.get("dist_tank")
            if isinstance(tank, (int, float)) and not isinstance(tank, bool) and tank >= 0:
                sensors["tank_distance_sensor"] = {"value": float(tank), "status": "ok"}
                # Block pump start ONLY when tank sensor clearly reports tank is full (0 < cm <= pump_full_cm)
                self.water_level_safe = not (0 < float(tank) <= self.pump_full_cm)
            else:
                sensors["tank_distance_sensor"] = {"value": None, "status": "unavailable"}
                self.water_level_safe = True

            door = d.get("dist_door")
            sensors["door_distance_sensor"] = (
                {"value": float(door), "status": "ok"} if isinstance(door, (int, float)) and not isinstance(door, bool) and door >= 0
                else {"value": None, "status": "unavailable"}
            )

            flow = d.get("flow")
            sensors["flow_sensor"] = (
                {"value": float(flow), "status": "ok"} if isinstance(flow, (int, float)) and not isinstance(flow, bool) and flow >= 0
                else {"value": None, "status": "unavailable"}
            )

            relays = d.get("r")
            if isinstance(relays, list) and len(relays) == 4:
                self.state["smart_home"]["water_pump"]["state"] = "on" if relays[0] else "off"
                self.state["smart_home"]["main_light"]["state"] = "on" if relays[1] else "off"
                self.state["smart_home"]["fan"]["state"] = "on" if relays[2] else "off"
                self.state["smart_home"]["outlet"]["state"] = "on" if relays[3] else "off"

            servo = d.get("servo")
            if isinstance(servo, (int, float)) and not isinstance(servo, bool):
                ang = int(servo)
                self.state["smart_home"]["door_servo"] = {
                    "state": "open" if ang > 10 else "closed",
                    "angle": ang,
                }

            auto_val = d.get("auto")
            if isinstance(auto_val, int) and not isinstance(auto_val, bool):
                self.state["smart_home"]["auto_mode"]["state"] = "on" if auto_val else "off"
            snap = deepcopy(self.state) if self._on_state else None
        if snap is not None:
            try:
                self._on_state(snap)
            except Exception:
                pass

    def wait_connected(self, timeout: float = 5.0) -> bool:
        return self._connected.wait(timeout)

    def snapshot(self):
        with self._lock:
            return deepcopy(self.state)

    def safety_snapshot(self):
        with self._lock:
            return {
                "door_servo_angle_limits": servo_angle_limits(),
                "water_level_safe": self.water_level_safe,
                "water_pump_max_runtime_seconds": self.pump_runtime_limit_seconds,
                "mqtt_connected": self._connected.is_set(),
                "device_online": self.device_online,
            }

    def supports(self, command: Command) -> bool:
        if command.device == "drive":
            return True
        if command.device in {"door_servo", "water_pump", "main_light", "fan", "outlet", "auto_mode"}:
            if command.device == "water_pump" and command.action == "turn_on":
                return self.water_level_safe is True and self.pump_runtime_limit_seconds is not None
            return True
        return False

    def _cancel_pump_timer(self):
        if self._pump_timer is not None:
            self._pump_timer.cancel()
            self._pump_timer = None
        self._pump_started_at = None

    def _auto_stop_pump(self):
        self._publish(json.dumps({"cmd": "relay", "ch": 1, "val": 0}))
        with self._lock:
            self.state["smart_home"]["water_pump"]["state"] = "off"
            self._pump_timer = None
            self._pump_started_at = None
            self.history.append({
                "status": "safety_stopped",
                "simulated": False,
                "device": "water_pump",
                "reason": "configured_runtime_limit",
            })

    def _publish(self, payload: str) -> bool:
        if self._client is None:
            return True
        if not self._connected.is_set():
            self._connected.wait(2.0)
        if not self._connected.is_set():
            return False
        info = self._client.publish(self.settings.mqtt_topic_cmd, payload, qos=0)
        return info.rc == 0

    def execute(self, command: Command):
        if not self.supports(command):
            raise ValueError("Water pump start rejected: tank is full or safety interlock active")

        if command.device == "drive":
            with self._lock:
                self.state["robot"]["drive"] = command.action
            result = {"status": "success", "simulated": True, "route": ["HomePod-Coco", "MockRobot"],
                      "command": command.model_dump()}
            self.history.append(result)
            return result

        payload = command_to_mqtt_payload(command)
        ok = self._publish(payload)
        result = {
            "status": "success" if ok else "failed",
            "simulated": False,
            "route": ["HomePod-Coco", "EMQX-TLS", "ESP32-S3", "STM32"],
            "command": command.model_dump(),
            "mqtt_payload": payload,
        }
        with self._lock:
            self.history.append(result)
            if ok:
                if command.device == "door_servo":
                    ang = 90 if command.action == "open" else 0 if command.action == "close" else int(round(command.parameters["angle"]))
                    self.state["smart_home"]["door_servo"] = {"state": "open" if ang > 10 else "closed", "angle": ang}
                    self.state["smart_home"]["auto_mode"]["state"] = "off"
                elif command.device in RELAY_CHANNELS:
                    on = command.action == "turn_on"
                    self.state["smart_home"][command.device]["state"] = "on" if on else "off"
                    self.state["smart_home"]["auto_mode"]["state"] = "off"
                    if command.device == "water_pump":
                        self._cancel_pump_timer()
                        if on and self.pump_runtime_limit_seconds:
                            self._pump_started_at = monotonic()
                            self._pump_timer = Timer(self.pump_runtime_limit_seconds, self._auto_stop_pump)
                            self._pump_timer.daemon = True
                            self._pump_timer.start()
                elif command.device == "auto_mode":
                    self.state["smart_home"]["auto_mode"]["state"] = "on" if command.action == "turn_on" else "off"
        return result

    def close(self):
        self._cancel_pump_timer()
        if self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None


def create_firmware(settings, *, on_state=None):
    if getattr(settings, "execution_mode", "simulation") == "mqtt":
        return MqttSmartHomeFirmware(settings, on_state=on_state)
    return MockFirmware()
