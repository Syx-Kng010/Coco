import json
import pytest

from ai.commands import audit, parse_commands
from ai.local_router import resolve_local
from communication.mqtt_firmware import MqttSmartHomeFirmware, command_to_mqtt_payload
from config.settings import Settings
from core.dispatcher import dispatch
from core.validator import validate_output


def mqtt_settings():
    return Settings(
        execution_mode="mqtt",
        fast_router=True,
        mqtt_host="example.emqxsl.com",
        mqtt_port=8883,
        mqtt_user="smarthome",
        mqtt_pass="1",
        mqtt_tls=True,
        pump_full_cm=6.0,
    )


@pytest.mark.parametrize("phrase,device,action,expected_payload", [
    ("bật đèn chính", "main_light", "turn_on", {"cmd": "relay", "ch": 2, "val": 1}),
    ("tắt đèn phòng khách", "main_light", "turn_off", {"cmd": "relay", "ch": 2, "val": 0}),
    ("bật quạt mát", "fan", "turn_on", {"cmd": "relay", "ch": 3, "val": 1}),
    ("tắt quạt", "fan", "turn_off", {"cmd": "relay", "ch": 3, "val": 0}),
    ("bật ổ cắm", "outlet", "turn_on", {"cmd": "relay", "ch": 4, "val": 1}),
    ("tắt ổ cắm điện", "outlet", "turn_off", {"cmd": "relay", "ch": 4, "val": 0}),
    ("bật máy bơm", "water_pump", "turn_on", {"cmd": "relay", "ch": 1, "val": 1}),
    ("tắt bơm nước", "water_pump", "turn_off", {"cmd": "relay", "ch": 1, "val": 0}),
    ("mở cửa", "door_servo", "open", {"cmd": "servo", "val": 90}),
    ("đóng cửa chính", "door_servo", "close", {"cmd": "servo", "val": 0}),
    ("bật chế độ tự động", "auto_mode", "turn_on", {"cmd": "auto", "val": 1}),
    ("chuyển sang chế độ thủ công", "auto_mode", "turn_off", {"cmd": "auto", "val": 0}),
])
def test_vietnamese_smart_home_commands_map_to_stm32_mqtt(phrase, device, action, expected_payload):
    proposal = parse_commands(phrase)
    assert proposal is not None
    assert proposal["intent"] == "smart_home_control"
    assert proposal["commands"] == [{"device": device, "action": action, "parameters": {}}]
    assert audit(phrase, proposal)["passed"] is True
    validated = validate_output(proposal)
    assert json.loads(command_to_mqtt_payload(validated.commands[0])) == expected_payload


def test_mqtt_firmware_ingests_stm32_telemetry_and_enforces_pump_safety():
    pushed = []
    fw = MqttSmartHomeFirmware(mqtt_settings(), connect=False, on_state=pushed.append)
    try:
        # Dry desk (dist_tank=-3 out of range): pump allowed for demo
        fw.ingest_telemetry({"t": 30.3, "h": 61, "light": 1, "dist_door": 42, "dist_tank": -3, "flow": 0.0, "r": [0, 1, 0, 0], "servo": 0, "auto": 0})
        snap = fw.snapshot()
        assert len(pushed) == 1 and pushed[0]["sensors"]["environment_sensor"]["value"] == 30.3
        assert snap["sensors"]["humidity_sensor"] == {"value": 61.0, "status": "ok"}

        # CloudBackendClient._context must strip extended keys so Cloudflare Worker stays 200 OK
        from ai.cloud_client import CloudBackendClient
        cloud_ctx = CloudBackendClient._context({"state": snap, "safety": fw.safety_snapshot()})
        assert set(cloud_ctx["state"]["smart_home"]) == {"door_servo", "water_pump"}
        assert "humidity_sensor" not in cloud_ctx["sensors"]
        assert set(cloud_ctx["safety"]) == {"door_servo_angle_limits", "water_level_safe", "water_pump_max_runtime_seconds"}
        assert snap["sensors"]["environment_sensor"] == {"value": 30.3, "status": "ok"}
        assert snap["environment_extra"]["humidity"] == 61.0
        assert snap["sensors"]["tank_distance_sensor"] == {"value": None, "status": "unavailable"}
        assert snap["smart_home"]["main_light"]["state"] == "on"
        assert fw.water_level_safe is True

        # Local router answers live temp + humidity in natural Vietnamese
        reply = resolve_local("nhiệt độ trong nhà bao nhiêu", {"state": snap, "local_time": "2026-12-19T16:45:00+07:00"})
        assert "30.3°C" in reply["response"] and "61%" in reply["response"]

        # Tank full (dist_tank = 4 cm <= 6 cm): pump start MUST be rejected
        fw.ingest_telemetry({"t": 30.3, "h": 61, "light": 0, "dist_door": 42, "dist_tank": 4, "flow": 0.0, "r": [0, 0, 0, 0], "servo": 0, "auto": 0})
        assert fw.water_level_safe is False
        pump_on = validate_output(parse_commands("bật máy bơm"))
        with pytest.raises(ValueError, match="Water pump start rejected"):
            dispatch(pump_on, fw)

        # Tank low (dist_tank = 19 cm > 6 cm): pump start allowed
        fw.ingest_telemetry({"t": 30.3, "h": 61, "light": 0, "dist_door": 42, "dist_tank": 19, "flow": 0.0, "r": [0, 0, 0, 0], "servo": 0, "auto": 0})
        assert fw.water_level_safe is True
        results = dispatch(pump_on, fw)
        assert results[0]["status"] == "success"
        assert json.loads(results[0]["mqtt_payload"]) == {"cmd": "relay", "ch": 1, "val": 1}
    finally:
        fw.close()
