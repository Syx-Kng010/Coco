import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Detection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    label: str = Field(min_length=1, max_length=80)
    confidence: float = Field(ge=0, le=1)
    bbox: list[float] = Field(min_length=4, max_length=4)


def load_detections(path: str | Path) -> list[dict]:
    path = Path(path)
    if path.stat().st_size > 64_000:
        raise ValueError("Detection file too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"detections"}:
        raise ValueError("Expected {detections: [...]} from a YOLO adapter")
    if not isinstance(data["detections"], list) or len(data["detections"]) > 32:
        raise ValueError("At most 32 detections allowed")
    return [d.model_dump() for d in map(Detection.model_validate, data["detections"])
            if d.confidence >= 0.5]
