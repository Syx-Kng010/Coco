"""Hardware safety bounds are explicit configuration, never inferred defaults."""
import math
import os

from dotenv import load_dotenv

from config.settings import ROOT

load_dotenv(ROOT / ".env", override=False)


def _configured_number(name):
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be numeric") from error
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def servo_angle_limits():
    minimum = _configured_number("DOOR_SERVO_MIN_ANGLE")
    maximum = _configured_number("DOOR_SERVO_MAX_ANGLE")
    if minimum is None and maximum is None:
        return None
    if minimum is None or maximum is None or minimum >= maximum:
        raise ValueError("Configure both valid DOOR_SERVO_MIN_ANGLE and DOOR_SERVO_MAX_ANGLE")
    return minimum, maximum


def pump_max_runtime_seconds():
    value = _configured_number("WATER_PUMP_MAX_RUNTIME_SECONDS")
    if value is not None and value <= 0:
        raise ValueError("WATER_PUMP_MAX_RUNTIME_SECONDS must be positive")
    return value
