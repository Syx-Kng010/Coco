"""Independent sensor telemetry validation; units and alert thresholds are unspecified."""
import json

from jsonschema import Draft202012Validator

from config.settings import ROOT


def load_telemetry_schema():
    return json.loads((ROOT / "config/sensor_telemetry_schema.json").read_text(encoding="utf-8"))


def validate_sensor_telemetry(data: dict) -> dict:
    Draft202012Validator(load_telemetry_schema()).validate(data)
    return data
